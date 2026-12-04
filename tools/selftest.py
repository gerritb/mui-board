#!/usr/bin/env python3
"""Hardware self-test for the mui Board. Run on the Board: sudo python3 tools/selftest.py [--touch]

Checks display, EC, touch device, speaker->mic loopback, volume and mixing (through PipeWire,
which owns the sound card), the voice satellite service and RTC, and prints PASS/FAIL per part.
--touch additionally waits up to 15 s for a finger on the wood.
"""
import math
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from muiboard.display import Display, text_image  # noqa: E402
from muiboard.ec import EC  # noqa: E402

RATE = 48000
results = []


def check(name):
    def deco(fn):
        def run():
            try:
                detail = fn() or ""
                results.append((name, True, detail))
            except Exception as ex:  # report and continue with the next part
                results.append((name, False, f"{type(ex).__name__}: {ex}"))
        return run
    return deco


@check("display")
def t_display():
    d = Display()
    v = d.version()
    d.show(text_image("selftest", 20))
    d.on(fade=1, brightness=50)
    return f"LED MCU fw {v}"


@check("ec")
def t_ec():
    s = EC().status()
    assert s.power_good, "power not good"
    return f"fw {s.version}, power good"


@check("touch")
def t_touch():
    from muiboard.touch import find_touch_device, touches

    dev = find_touch_device()
    if "--touch" not in sys.argv:
        return f"{dev.path} present (run with --touch to test a tap)"
    got = []
    threading.Thread(target=lambda: got.append(next(touches(dev))), daemon=True).start()
    end = time.time() + 15
    print("  touch the wood now…", flush=True)
    while not got and time.time() < end:
        time.sleep(0.05)
    assert got, "no touch within 15 s"
    return f"tap at x={got[0].x:.0f} y={got[0].y:.0f}"


def _rms_db(samples):
    return 20 * math.log10(math.sqrt(sum((s / 2**31) ** 2 for s in samples) / len(samples)) + 1e-12)


TMP = tempfile.mkdtemp()
os.chmod(TMP, 0o777)  # the audio user writes the recording here
BEEP = os.path.join(TMP, "beep.wav")


def _make_beep():
    """1 s file: 0.5 s silence, 0.75 s 660 Hz at -22 dBFS (cut at 1 s), fades to avoid clicks."""
    if os.path.exists(BEEP):
        return
    with wave.open(BEEP, "wb") as w:
        w.setnchannels(2), w.setsampwidth(4), w.setframerate(RATE)
        frames = bytearray()
        for i in range(RATE):
            k = i - RATE // 2
            v = 0
            if 0 <= k < int(0.75 * RATE):
                env = min(1, k / 2000, (int(0.75 * RATE) - k) / 2000)
                v = int(0.08 * 2**31 * env * math.sin(2 * math.pi * 660 * i / RATE))
            frames += struct.pack("<ii", v, v)
        w.writeframes(bytes(frames))


AUDIO_USER = os.environ.get("SUDO_USER") or "pi"


def _pw(cmd, **kw):
    """Run an audio command in the PipeWire session of the audio user (we usually run as root)."""
    uid = subprocess.run(["id", "-u", AUDIO_USER], capture_output=True, text=True, check=True).stdout.strip()
    full = ["env", f"XDG_RUNTIME_DIR=/run/user/{uid}", *cmd]
    if os.geteuid() == 0:
        full = ["sudo", "-u", AUDIO_USER, *full]
    return subprocess.Popen(full, **kw) if kw.pop("background", False) else subprocess.run(full, **kw)


def _loopback(play_dev="pipewire", rec_dev="pipewire"):
    """Play the beep while recording; return mic level (dBFS) before and during the beep."""
    _make_beep()
    rec = os.path.join(TMP, "rec.wav")
    recp = _pw(["arecord", "-q", "-D", rec_dev, "-f", "S32_LE", "-r", str(RATE), "-c", "2", "-d", "2", rec], background=True)
    time.sleep(0.3)
    _pw(["aplay", "-q", "-D", play_dev, BEEP], check=True)
    recp.wait(timeout=10)
    with wave.open(rec) as w:
        n = w.getnframes()
        data = struct.unpack(f"<{n * 2}i", w.readframes(n))
    mic = data[0::2]
    return _rms_db(mic[int(0.05 * RATE): int(0.45 * RATE)]), _rms_db(mic[int(0.7 * RATE): int(1.2 * RATE)])


def _sink_volume(value=None):
    if value is not None:
        _pw(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", value], check=True)
    out = _pw(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], capture_output=True, text=True, check=True).stdout
    return out.split()[1]  # "Volume: 1.00" -> "1.00"


@check("audio loopback")
def t_audio():
    quiet, loud = _loopback()
    assert quiet > -120, "mic delivers digital silence"
    assert loud - quiet > 10, f"speaker not heard by mic ({quiet:.0f} -> {loud:.0f} dBFS)"
    return f"mic {quiet:.0f} dBFS idle, {loud:.0f} dBFS during beep (+{loud - quiet:.0f} dB)"


@check("volume (pipewire)")
def t_volume():
    before = _sink_volume()
    try:
        _sink_volume("1.0")
        _, full = _loopback()
        _sink_volume("0.75")  # wpctl volumes are cubic: 0.75^3 = -7.5 dB
        _, lower = _loopback()
    finally:
        _sink_volume(before)
    drop = full - lower
    assert 4 < drop < 11, f"expected ~7.5 dB quieter at 0.75, measured {drop:.1f} dB"
    return f"1.00 -> 0.75: {drop:.1f} dB quieter (expected 7.5); restored to {before}"


@check("mixing (pipewire)")
def t_mixing():
    _make_beep()
    procs = [_pw(["aplay", "-q", "-D", "pipewire", BEEP], background=True) for _ in range(2)]
    codes = [p.wait(timeout=10) for p in procs]
    assert codes == [0, 0], f"parallel playback failed, exit codes {codes}"
    return "two players at once OK"


@check("voice satellite")
def t_voice():
    state = subprocess.run(["systemctl", "is-active", "linux-voice-assistant"], capture_output=True, text=True).stdout.strip()
    assert state == "active", f"linux-voice-assistant is {state}"
    ports = subprocess.run(["ss", "-ltnH"], capture_output=True, text=True, check=True).stdout
    assert ":6053 " in ports, "ESPHome API port 6053 not listening"
    player = subprocess.run(["systemctl", "is-active", "sendspin-cli"], capture_output=True, text=True).stdout.strip()
    assert player == "active", f"sendspin-cli is {player}"
    assert os.path.exists("/run/sendspin-cli/control.sock"), "sendspin control socket missing (LVA can't duck it)"
    return "linux-voice-assistant active, ESPHome API on :6053, sendspin-cli active"


@check("rtc")
def t_rtc():
    assert os.path.exists("/dev/rtc0"), "/dev/rtc0 missing"
    try:
        with open("/sys/class/rtc/rtc0/time") as f:
            return f"MCP7940x, time {f.read().strip()}"
    except OSError:
        return "MCP7940x present, time not set yet (no battery)"


if __name__ == "__main__":
    for t in (t_display, t_ec, t_touch, t_audio, t_volume, t_mixing, t_voice, t_rtc):
        t()
    width = max(len(n) for n, _, _ in results)
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name:<{width}}  {detail}")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)
