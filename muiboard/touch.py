"""Touch input from the Wacom I2C-HID controller, mapped to display pixels."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Iterator

from .display import HEIGHT, WIDTH

# Linux input event codes (linux/input-event-codes.h), so the mapper works without evdev.
EV_SYN, EV_ABS = 0x00, 0x03
SYN_REPORT = 0
ABS_MT_SLOT, ABS_MT_POSITION_X, ABS_MT_POSITION_Y, ABS_MT_TRACKING_ID = 0x2F, 0x35, 0x36, 0x39


@dataclass
class Touch:
    kind: str  # "down", "move" or "up"
    slot: int  # finger index 0..9
    x: float  # display pixels, 0..167
    y: float  # display pixels, 0..31


class TouchMapper:
    """Turns raw multitouch (protocol B) events into per-finger down/move/up Touches."""

    def __init__(self, max_x: int, max_y: int):
        self.sx = (WIDTH - 1) / max_x
        self.sy = (HEIGHT - 1) / max_y
        self._slot = 0
        self._state: dict[int, dict] = {}
        self._changed: set[int] = set()

    def _s(self, slot: int) -> dict:
        return self._state.setdefault(slot, {"x": 0, "y": 0, "active": False, "new": False})

    def feed(self, type_: int, code: int, value: int) -> list[Touch]:
        if type_ == EV_ABS:
            if code == ABS_MT_SLOT:
                self._slot = value
            elif code == ABS_MT_TRACKING_ID:
                s = self._s(self._slot)
                if value == -1:
                    s["active"] = False
                else:
                    s["active"], s["new"] = True, True
                self._changed.add(self._slot)
            elif code in (ABS_MT_POSITION_X, ABS_MT_POSITION_Y):
                self._s(self._slot)["x" if code == ABS_MT_POSITION_X else "y"] = value
                self._changed.add(self._slot)
            return []
        if type_ == EV_SYN and code == SYN_REPORT:
            out = []
            for sl in sorted(self._changed):
                s = self._state[sl]
                kind = "up" if not s["active"] else ("down" if s["new"] else "move")
                s["new"] = False
                out.append(Touch(kind, sl, s["x"] * self.sx, s["y"] * self.sy))
            self._changed.clear()
            return out
        return []

    def run(self, events: Iterable) -> Iterator[Touch]:
        for ev in events:
            yield from self.feed(ev.type, ev.code, ev.value)


def find_touch_device():
    import evdev

    for path in evdev.list_devices():
        dev = evdev.InputDevice(path)
        if ABS_MT_POSITION_X in dict(dev.capabilities().get(EV_ABS, [])):
            return dev
    raise FileNotFoundError("no multitouch device found (is the mui-wacom overlay loaded?)")


def touches(dev=None) -> Iterator[Touch]:
    """Yield Touch events forever (blocking)."""
    dev = dev or find_touch_device()
    caps = dict(dev.capabilities(absinfo=True)[EV_ABS])
    mapper = TouchMapper(caps[ABS_MT_POSITION_X].max, caps[ABS_MT_POSITION_Y].max)
    yield from mapper.run(dev.read_loop())


if __name__ == "__main__":
    for t in touches():
        print(t, flush=True)
