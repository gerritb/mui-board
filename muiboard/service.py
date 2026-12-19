"""mui Board service: touch gestures -> local actions + Home Assistant, cozy display.

Runs on the Board as root (serial ports, touch device, GPIO): python3 -m muiboard.service

- Reads gestures from the wood and runs the local action configured for each one
  (talk to the assistant, volume, stop, display brightness ...) through Linux Voice
  Assistant's peripheral API v1 (ws://127.0.0.1:6055/v1).
- Shows the cozy house (muiboard.scene / muiboard.ui): tap a floor, then a room, then its
  light or shutter. The assistant's states (listening, thinking ...) are drawn over it.
- Sends every gesture to connected clients (the Home Assistant integration) over a
  WebSocket API on port 6056, announced over mDNS as _muiboard._tcp.

API (JSON per message):
  board -> client  {"type": "hello", "device": {...}, "gestures": [...], "actions": {...},
                    "config": {"actions": {...}, "brightness": int}, "assist": {...}}
                   {"type": "gesture", "gesture": "2f_swipe_up", "x": int, "y": int, "action": str}
                   {"type": "config", "config": {...}}            (after any change)
                   {"type": "assist", "state": {...}}             (LVA state changed)
                   {"type": "room_action", "room": area_id, "what": "light_toggle"|"cover_toggle"}
  client -> board  {"type": "set_actions", "actions": {"tap": "assist", ...}}
                   {"type": "set_brightness", "brightness": 1..100}
                   {"type": "set_volume", "volume": 0..100}   (LVA's shared volume, = its media player)
                   {"type": "show_text", "text": str, "seconds": float}  (until touched; "" clears)
                   {"type": "set_home", "home": {...}}         (zones and rooms, see muiboard.ui)
                   {"type": "states", "states": {...}}         (lights, shutters, weather, night,
                                                                "display": {"quiet": [from, until], "lux": n})
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import socket
import threading
import time
from dataclasses import asdict
from typing import Optional

import websockets

from . import __version__, ambient, scene
from .actions import ACTIONS, DEFAULT_ACTIONS, GESTURES, AssistState, clean_actions, gesture_id, plan
from .ui import IDLE_BACK_S, Ui

log = logging.getLogger("muiboard")

API_PORT = 6056
LVA_URL = "ws://127.0.0.1:6055/v1"
CONFIG_FILE = os.environ.get("MUIBOARD_CONFIG", "/var/lib/muiboard/config.json")
BRIGHTNESS_STEP = 15
FEEDBACK_S = 1.5
FRAME_S = 0.25  # how often the picture is recomposed (animation changes once a second)


# ----------------------------------------------------------------------------- config

def load_config() -> dict:
    cfg = {"actions": dict(DEFAULT_ACTIONS), "brightness": 60}
    try:
        with open(CONFIG_FILE) as f:
            disk = json.load(f)
        cfg["actions"] = clean_actions(disk.get("actions", cfg["actions"]))
        cfg["brightness"] = int(max(1, min(100, disk.get("brightness", cfg["brightness"]))))
    except FileNotFoundError:
        pass
    except (ValueError, OSError) as e:
        log.warning("config %s unreadable (%s), using defaults", CONFIG_FILE, e)
    return cfg


def save_config(cfg: dict) -> None:
    os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, CONFIG_FILE)


def wifi_mac(iface: str = "wlan0") -> str:
    try:
        with open(f"/sys/class/net/{iface}/address") as f:
            return f.read().strip()
    except OSError:
        return ""


# ----------------------------------------------------------------------------- display

class Screen:
    """Owns the LED display in its own thread and shows the newest picture it was given."""

    REASSERT_S = 30.0  # say "on" again this often
    EARLY_S, EARLY_REASSERT_S = 120.0, 3.0  # right after start (a cold power-up) much more often

    def __init__(self, brightness: int):
        self.brightness = brightness
        self.dark = False  # quiet hours: the panel is off
        self._img = None
        self._changed = False
        self._cv = threading.Condition()
        threading.Thread(target=self._run, daemon=True, name="screen").start()

    def put(self, img) -> None:
        with self._cv:
            self._img = img
            self._cv.notify()

    def set_brightness(self, b: int) -> None:
        with self._cv:
            if b != self.brightness:
                self.brightness, self._changed = b, True
                self._cv.notify()

    def set_dark(self, dark: bool) -> None:
        with self._cv:
            if dark != self.dark:
                self.dark, self._changed = dark, True
                self._cv.notify()

    def _run(self) -> None:
        from .display import Display

        disp, lit, shown, last_on = None, False, None, 0.0
        started = time.monotonic()
        while True:
            every = self.EARLY_REASSERT_S if time.monotonic() - started < self.EARLY_S else self.REASSERT_S
            with self._cv:
                self._cv.wait_for(lambda: self._changed or (self._img is not shown and not self.dark),
                                  timeout=every)
                img, changed, dark = self._img, self._changed, self.dark
                self._changed = False
            try:
                if disp is None:
                    disp, lit = Display(), False
                if dark:  # no pictures while dark: a refresh might light the panel
                    if lit or changed or time.monotonic() - last_on > every:
                        disp.off(fade=2)
                        lit, last_on = False, time.monotonic()
                    continue
                if img is not None and img is not shown:
                    disp.show(img)
                    shown = img
                if shown is not None and not lit:
                    disp.on(fade=1, brightness=self.brightness)
                    lit, last_on = True, time.monotonic()
                elif lit and (changed or time.monotonic() - last_on > every):
                    # After a cold power-up the panel can come up after its MCU took our first
                    # "on": it then shows nothing although every frame is acknowledged. Saying
                    # "on" again now and then heals that (and any other panel hiccup).
                    disp.on(fade=0, brightness=self.brightness)
                    last_on = time.monotonic()
            except Exception:  # a display hiccup must not kill the service
                log.exception("display error")
                disp, shown = None, None
                time.sleep(1)


# ----------------------------------------------------------------------------- service

class Service:
    def __init__(self):
        self.cfg = load_config()
        self.state = AssistState()
        self.ui = Ui()
        self.screen = Screen(self.cfg["brightness"])
        self.awake_until = 0.0  # a touch in the quiet hours lights the display this long
        self.overlay: Optional[tuple] = None  # (what, value, until or None)
        self.clients: set = set()
        self.lva = None  # websocket to LVA while connected
        self.device = {
            "name": "mui Board",
            "mac": wifi_mac(),
            "host": socket.gethostname(),
            "version": __version__,
            "model": "mui Board Gen 2",
        }

    # --- clients (Home Assistant)

    def hello(self) -> dict:
        return {"type": "hello", "device": self.device, "gestures": GESTURES, "actions": ACTIONS,
                "config": self.cfg, "assist": asdict(self.state)}

    async def broadcast(self, msg: dict) -> None:
        if not self.clients:
            return
        raw = json.dumps(msg)
        for ws in list(self.clients):
            try:
                await ws.send(raw)
            except Exception:
                self.clients.discard(ws)

    async def handle_client(self, ws) -> None:
        peer = getattr(ws, "remote_address", None)
        log.info("client connected: %s", peer)
        self.clients.add(ws)
        try:
            await ws.send(json.dumps(self.hello()))
            async for raw in ws:
                try:
                    await self.on_client_message(json.loads(raw))
                except (ValueError, TypeError, KeyError) as e:
                    log.warning("bad message from %s: %s", peer, e)
        except websockets.ConnectionClosed:
            pass  # client went away without a close frame (HA restart, network)
        finally:
            self.clients.discard(ws)
            log.info("client gone: %s", peer)

    async def on_client_message(self, msg: dict) -> None:
        t = msg.get("type")
        if t == "set_actions":
            self.cfg["actions"] = clean_actions(msg["actions"])
            save_config(self.cfg)
            await self.broadcast({"type": "config", "config": self.cfg})
        elif t == "set_volume":
            await self.lva_send("set_volume", {"volume": max(0, min(100, int(msg["volume"]))) / 100})
        elif t == "set_brightness":
            await self.set_brightness(int(msg["brightness"]))
        elif t == "show_text":
            text, seconds = str(msg["text"])[:200].strip(), float(msg.get("seconds", 5))
            log.info("message for %.0f s: %s", seconds, text)
            self.show_overlay("text", text, seconds) if text else self.show_overlay(None)
        elif t == "set_home":
            self.ui.set_home(msg["home"])
            log.info("home: %s lang=%s", ", ".join(f"{z['id']}={len(z['rooms'])}" for z in msg["home"].get("zones", [])),
                     msg["home"].get("lang"))
        elif t == "states":
            old = self._states_summary()
            self.ui.set_states(msg["states"])
            if self._states_summary() != old:
                log.info("states: %s", self._states_summary())
        else:
            log.warning("unknown message type %r", t)

    def _states_summary(self) -> str:
        st = self.ui.states
        rooms = st.get("rooms", {})
        w = st.get("weather") or {}
        present = sorted(r for r, v in rooms.items() if v.get("present"))
        heaters = sum(1 for v in rooms.values() if v.get("climate"))
        music = sorted(r for r, v in rooms.items() if (v.get("media") or {}).get("state") == "playing")
        return (f"weather={w.get('condition')} {w.get('temp')} night={st.get('night')} "
                f"forecast={len(st.get('forecast') or [])} heaters={heaters} present={present} music={music} "
                f"vacuum={st.get('vacuum')} trash={st.get('trash')} cars={st.get('cars')} "
                f"wallbox={st.get('wallbox')} solar,battery={self.ui.energy()} display={st.get('display')} washer={st.get('washer')} solar_today={(st.get('energy') or {}).get('today_kwh')}kWh/{sum(1 for v in (st.get('energy') or {}).get('hours') or [] if v is not None)}h appliances={ {r: s.get('appliance') for r, s in st.get('rooms', {}).items() if s.get('appliance') is not None} }")

    async def set_brightness(self, b: int, feedback: bool = False) -> None:
        b = max(1, min(100, b))
        self.cfg["brightness"] = b
        self.screen.set_brightness(b)
        if feedback:
            self.show_overlay("level", b / 100, FEEDBACK_S)
        save_config(self.cfg)
        await self.broadcast({"type": "config", "config": self.cfg})

    # --- display

    def show_overlay(self, what: Optional[str], value=None, seconds: Optional[float] = None) -> None:
        """Draw `what` over the house; None removes a lasting overlay."""
        if what is None:
            self.overlay = None
        else:
            self.overlay = (what, value, None if seconds is None else time.monotonic() + seconds)

    def compose(self, now: float):
        if self.overlay:
            what, value, until = self.overlay
            if until is None or now < until:
                return scene.overlay(what, value)
            self.overlay = None
            if self.state.timer_ringing:
                self.overlay = ("timer", None, None)
                return scene.overlay("timer")
        return self.ui.frame(int(time.time()) % 2, time.strftime("%H:%M"))

    def quiet_now(self) -> bool:
        d = self.ui.states.get("display") or {}
        q = d.get("quiet") or (None, None)
        t = time.localtime()
        return ambient.quiet(t.tm_hour * 60 + t.tm_min, q[0], q[1])

    def dark(self, now: float) -> bool:
        """Off in the quiet hours, unless touched a moment ago or the assistant talks."""
        return self.quiet_now() and now >= self.awake_until and self.overlay is None

    def brightness(self) -> int:
        disp = self.ui.states.get("display") or {}
        lux = disp.get("lux")
        b = ambient.brightness(lux, self.cfg["brightness"], bool(disp.get("lit")))
        # small changes of the room's light don't make the display flicker
        if lux is not None and abs(b - self.screen.brightness) < 3 and ambient.LOWEST < b < self.cfg["brightness"]:
            return self.screen.brightness
        return b

    async def display_loop(self) -> None:
        last = None
        while True:
            try:
                now = time.monotonic()
                for req in self.ui.tick(now):
                    await self.broadcast(req)
                self.screen.set_dark(self.dark(now))
                b = self.brightness()
                if b != self.screen.brightness:
                    disp = self.ui.states.get("display") or {}
                    log.info("display brightness %d%% (room %s lx%s, top %d%%)", b, disp.get("lux"),
                             ", lamps on" if disp.get("lit") else "", self.cfg["brightness"])
                self.screen.set_brightness(b)
                img = self.compose(now)
                raw = img.tobytes()
                if raw != last:
                    last = raw
                    self.screen.put(img)
            except Exception:
                log.exception("compose error")
            await asyncio.sleep(FRAME_S)

    # --- gestures

    async def on_gesture(self, g) -> None:
        gid = gesture_id(g)
        if gid is None:
            return
        now = time.monotonic()
        if self.quiet_now():
            woke = now >= self.awake_until and self.overlay is None
            self.awake_until = now + IDLE_BACK_S
            if woke:  # the first touch in the dark only lights the display
                self.ui.go_home()
                log.info("gesture %s: display woken (quiet hours)", gid)
                return
        if self.overlay and self.overlay[2] is not None:
            self.overlay = None  # a touch ends feedback bars / messages at once
        consumed, requests = self.ui.gesture(g, gid)
        action = "ui" if consumed else self.cfg["actions"].get(gid, "none")
        for req in requests:
            if req["type"] == "local":  # e.g. the cat: the assistant, run here
                action = req["action"]
                await self.run_action(action)
            else:
                await self.broadcast(req)
        log.info("gesture %s @ %.0f,%.0f -> %s", gid, g.x, g.y, action)
        if not consumed:
            await self.run_action(action)
        await self.broadcast({"type": "gesture", "gesture": gid, "x": round(g.x), "y": round(g.y),
                              "action": action})

    async def run_action(self, action: str) -> None:
        for target, cmd in plan(action, self.state):
            if target == "lva":
                await self.lva_send(cmd)
            elif cmd == "brightness_up":
                await self.set_brightness(self.cfg["brightness"] + BRIGHTNESS_STEP, feedback=True)
            elif cmd == "brightness_down":
                await self.set_brightness(self.cfg["brightness"] - BRIGHTNESS_STEP, feedback=True)

    def gesture_thread(self, loop: asyncio.AbstractEventLoop) -> None:
        from .gestures import gestures

        while True:
            try:
                for g in gestures():
                    if g.kind != "drag":
                        asyncio.run_coroutine_threadsafe(self.on_gesture(g), loop)
            except Exception:
                log.exception("touch error, retrying in 5 s")
                time.sleep(5)

    # --- Linux Voice Assistant

    async def lva_send(self, cmd: str, data: dict | None = None) -> None:
        if self.lva is None:
            log.warning("LVA not connected, dropped %s", cmd)
            return
        msg = {"command": cmd}
        if data is not None:
            msg["data"] = data
        await self.lva.send(json.dumps(msg))

    def on_lva_event(self, event: str, data: dict) -> None:
        self.state.update(event, data)
        if event in ("wake_word_detected", "listening"):
            self.show_overlay("listening")
        elif event == "thinking":
            self.show_overlay("thinking")
        elif event == "tts_speaking":
            self.show_overlay("speaking")
        elif event == "timer_ringing":
            self.show_overlay("timer")
        elif event in ("idle", "pipeline_error", "timer_auto_stopped"):
            self.show_overlay("timer" if self.state.timer_ringing else None)
        elif event == "volume_changed" and not self.state.busy:
            self.show_overlay("level", self.state.volume, FEEDBACK_S)

    async def lva_loop(self) -> None:
        while True:
            try:
                async with websockets.connect(LVA_URL) as ws:
                    self.lva = ws
                    log.info("connected to LVA")
                    async for raw in ws:
                        msg = json.loads(raw)
                        if "event" in msg:
                            before = asdict(self.state)
                            self.on_lva_event(msg["event"], msg.get("data") or {})
                            if asdict(self.state) != before:
                                await self.broadcast({"type": "assist", "state": asdict(self.state)})
            except (OSError, Exception) as e:  # LVA restarting is normal
                log.info("LVA connection: %s, retrying", e)
            finally:
                self.lva = None
            await asyncio.sleep(3)

    # --- mDNS

    async def advertise(self):
        from zeroconf import IPVersion, ServiceInfo
        from zeroconf.asyncio import AsyncZeroconf

        ip = _own_ip()
        info = ServiceInfo(
            "_muiboard._tcp.local.",
            f"mui Board {self.device['mac'][-5:].replace(':', '')}._muiboard._tcp.local.",
            addresses=[socket.inet_aton(ip)],
            port=API_PORT,
            properties={"mac": self.device["mac"], "version": __version__, "model": self.device["model"]},
            server=f"{self.device['host']}.local.",
        )
        azc = AsyncZeroconf(ip_version=IPVersion.V4Only)
        await azc.async_register_service(info)
        log.info("advertised _muiboard._tcp on %s:%d", ip, API_PORT)
        return azc

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        threading.Thread(target=self.gesture_thread, args=(loop,), daemon=True, name="touch").start()
        asyncio.create_task(self.display_loop())
        async with websockets.serve(self.handle_client, "0.0.0.0", API_PORT):
            log.info("API on :%d", API_PORT)
            azc = await self.advertise()
            try:
                await self.lva_loop()
            finally:
                await azc.async_close()


def _own_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # no packet is sent, this only picks the outgoing interface
        return s.getsockname()[0]
    finally:
        s.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("websockets").setLevel(logging.WARNING)
    asyncio.run(Service().run())


if __name__ == "__main__":
    main()
