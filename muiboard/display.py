"""Driver for the 168x32 one-bit LED matrix behind the wood (LED MCU on UART5).

Frames are [len16][cmd16][payload][sum8], with
len counting the bytes after the length field and sum8 covering those bytes too.
"""

from __future__ import annotations

import subprocess
import time

import serial
from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 168, 32

MODE_ON, MODE_REFRESH, MODE_OFF = 0, 1, 2


class DisplayError(IOError):
    pass


# --- pure protocol helpers (unit-tested) -------------------------------------------
def frame(body: bytes) -> bytes:
    """Wrap cmd+payload into a frame: length prefix and trailing checksum."""
    n = len(body) + 1
    pkt = bytearray([n >> 8, n & 0xFF]) + body
    pkt.append(sum(pkt[2:]) & 0xFF)
    return bytes(pkt)


def reply_ok(resp: bytes) -> bool:
    return len(resp) >= 5 and (sum(resp[2:-1]) & 0xFF) == resp[-1]


def pack_image(img: Image.Image) -> bytes:
    """Body of a full-frame 0x0002 command: header + 1 bpp rows, MSB = leftmost pixel."""
    img = img.convert("1")
    if img.size != (WIDTH, HEIGHT):
        img = img.resize((WIDTH, HEIGHT))
    px = img.load()
    body = bytearray([0x00, 0x02, 0, 0, 0, 0, 0, WIDTH, 0, HEIGHT])
    for y in range(HEIGHT):
        for x in range(0, WIDTH, 8):
            b = 0
            for i in range(8):
                b = (b << 1) | (1 if px[x + i, y] else 0)
            body.append(b)
    return bytes(body)


def display_body(mode: int, fade: int, duty: int) -> bytes:
    if mode not in (MODE_ON, MODE_REFRESH, MODE_OFF):
        raise ValueError(f"bad mode {mode}")
    return bytes([0x00, 0x03, max(0, min(4, fade)), max(0, min(100, duty)), mode])


class Display:
    def __init__(self, port: str = "/dev/ttyAMA5", reset_gpio: int = 24, reset: bool = True):
        self.reset_gpio = reset_gpio
        self.brightness = 60
        if reset:
            self.reset()
        self._ser = serial.Serial(port, 921600, timeout=2)

    # --- low level -----------------------------------------------------------------
    def reset(self) -> None:
        """Pulse the LED MCU reset line. The MCU doesn't answer until this has happened once."""
        g = str(self.reset_gpio)
        subprocess.run(["pinctrl", "set", g, "op", "dl"], check=True)
        time.sleep(0.02)
        subprocess.run(["pinctrl", "set", g, "dh"], check=True)
        time.sleep(0.5)
        subprocess.run(["pinctrl", "set", g, "dl"], check=True)
        time.sleep(0.6)

    def _send(self, body: bytes, resp_len: int = 6) -> bytes:
        pkt = frame(body)
        self._ser.reset_input_buffer()
        self._ser.write(pkt)
        self._ser.flush()
        resp = self._ser.read(resp_len)
        if not reply_ok(resp):
            raise DisplayError(f"bad/no reply {resp.hex()} to {pkt[:12].hex()}")
        return resp

    def _wait_ready(self, timeout: float = 2.0) -> None:
        end = time.monotonic() + timeout
        while self._send(bytes([0x80, 0x0A]), 9)[7] != 0:
            if time.monotonic() > end:
                raise DisplayError("LED MCU stayed busy")
            time.sleep(0.005)

    def _display(self, mode: int, fade: int, duty: int) -> None:
        self._wait_ready()
        self._send(display_body(mode, fade, duty))

    # --- public API ----------------------------------------------------------------
    def version(self) -> int:
        r = self._send(bytes([0x80, 0x00]), 7)
        return r[4] << 8 | r[5]

    def show(self, img: Image.Image) -> None:
        """Show a 168x32 image (any mode; non-black pixels light up)."""
        self._send(pack_image(img))
        self._display(MODE_REFRESH, 0, self.brightness)

    def on(self, fade: int = 2, brightness: int | None = None) -> None:
        """Turn the display on. fade 0..4, brightness 1..100."""
        if brightness is not None:
            self.brightness = max(1, min(100, brightness))
        self._display(MODE_ON, fade, self.brightness)

    def off(self, fade: int = 2) -> None:
        self._display(MODE_OFF, fade, 0)

    def close(self) -> None:
        self._ser.close()


def text_image(text: str, size: int = 22) -> Image.Image:
    """Render centred text into a display-sized image."""
    img = Image.new("1", (WIDTH, HEIGHT), 0)
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=size)
    l, t, r, b = d.textbbox((0, 0), text, font=font)
    d.text(((WIDTH - (r - l)) // 2 - l, (HEIGHT - (b - t)) // 2 - t), text, fill=1, font=font)
    return img


if __name__ == "__main__":
    import sys

    disp = Display()
    disp.show(text_image(" ".join(sys.argv[1:]) or "hello"))
    disp.on(fade=2)
