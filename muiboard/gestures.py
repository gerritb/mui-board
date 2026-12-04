"""Gestures on the wood: taps (1-3x), long press, swipe, drag, with 1-3 fingers and a position.

Pure and clock-driven so it can be tested without hardware: feed() it Touches with the time
they happened and call tick() regularly (taps are only reported once the multi-tap window
has passed, a long press fires while the finger is still down).

Positions are display pixels (x 0..167, y 0..31), like muiboard.touch.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterator, Optional

from .touch import Touch

MOVE_TOLERANCE = 10.0 # px a finger may wander and still count as a tap / long press
LONG_PRESS_S = 0.6  # held this long without moving -> long press
TAP_WINDOW_S = 0.35  # max gap between taps of a double/triple tap
TAP_MAX_S = 0.5  # a touch longer than this is no tap (but may still become a long press)
TAP_NEAR = 30.0  # px between taps of one multi-tap
SWIPE_MAX_S = 0.6  # a movement faster than this is a swipe, slower is only a drag
SWIPE_MIN_X = 25.0  # px horizontal travel for a left/right swipe
SWIPE_MIN_Y = 12.0  # px vertical travel for an up/down swipe (the wood is only 32 px high)
MAX_FINGERS = 3  # more fingers at once (a resting hand, a palm) is no gesture: ignored
WIDTH_RATIO = 2.0  # a left/right swipe may drift vertically by up to dx / WIDTH_RATIO


@dataclass
class Gesture:
    kind: str  # "tap", "long_press", "swipe", "drag"
    x: float  # where it started (tap: where the first tap was)
    y: float
    count: int = 1  # taps: 1, 2 or 3
    fingers: int = 1  # most fingers down at once before it moved / became a long press
    direction: Optional[str] = None  # swipe: "left", "right", "up", "down"
    phase: Optional[str] = None  # drag: "start", "move", "end"
    x2: Optional[float] = None  # swipe/drag: current or end position
    y2: Optional[float] = None
    at: float = 0.0  # when the touch began (same clock as feed()'s now)


class _Session:
    """One touch from the first finger down until the last finger is up."""

    def __init__(self, t: Touch, now: float):
        self.start = now
        self.x0, self.y0 = t.x, t.y
        self.x, self.y = t.x, t.y
        self.primary = t.slot
        self.down = {t.slot}
        self.fingers = 1
        self.moved = False
        self.long_fired = False


class GestureRecognizer:
    def __init__(self):
        self._s: Optional[_Session] = None
        self._tap: Optional[Gesture] = None  # pending tap, waiting for more taps
        self._tap_end = 0.0

    def feed(self, t: Touch, now: float) -> list[Gesture]:
        return [g for g in self._feed(t, now) if g.fingers <= MAX_FINGERS]

    def tick(self, now: float) -> list[Gesture]:
        return [g for g in self._tick(now) if g.fingers <= MAX_FINGERS]

    def _feed(self, t: Touch, now: float) -> list[Gesture]:
        out: list[Gesture] = []
        s = self._s
        if t.kind == "down":
            if s is None:
                s = self._s = _Session(t, now)
            else:
                s.down.add(t.slot)
                # once it moves or is a long press, the finger count is locked: a palm or
                # knuckle brushing the wood mid-swipe must not turn 3 fingers into 5
                if not (s.moved or s.long_fired):
                    s.fingers = max(s.fingers, len(s.down))
            return out
        if s is None:
            return out
        if t.kind == "move" and t.slot == s.primary:
            s.x, s.y = t.x, t.y
            if not s.moved and math.hypot(t.x - s.x0, t.y - s.y0) > MOVE_TOLERANCE and not s.long_fired:
                s.moved = True
                out += self._flush_tap()
                out.append(self._drag(s, "start"))
            elif s.moved:
                out.append(self._drag(s, "move"))
        elif t.kind == "up":
            if t.slot == s.primary:
                s.x, s.y = t.x, t.y
            s.down.discard(t.slot)
            if not s.down:
                out += self._end(s, now)
                self._s = None
        return out

    def _tick(self, now: float) -> list[Gesture]:
        out: list[Gesture] = []
        s = self._s
        if s and not s.moved and not s.long_fired and now - s.start >= LONG_PRESS_S:
            s.long_fired = True
            out += self._flush_tap()
            out.append(Gesture("long_press", s.x0, s.y0, fingers=s.fingers, at=s.start))
        if self._tap and self._s is None and now - self._tap_end > TAP_WINDOW_S:
            out += self._flush_tap()
        return out

    def _drag(self, s: _Session, phase: str) -> Gesture:
        return Gesture("drag", s.x0, s.y0, fingers=s.fingers, phase=phase, x2=s.x, y2=s.y, at=s.start)

    def _flush_tap(self) -> list[Gesture]:
        tap, self._tap = self._tap, None
        return [tap] if tap else []

    def _end(self, s: _Session, now: float) -> list[Gesture]:
        out: list[Gesture] = []
        if s.long_fired:
            return out
        if s.moved:
            out.append(self._drag(s, "end"))
            dx, dy = s.x - s.x0, s.y - s.y0
            if now - s.start <= SWIPE_MAX_S:
                if abs(dx) >= SWIPE_MIN_X and abs(dx) / (WIDTH_RATIO) >= abs(dy):
                    out.append(Gesture("swipe", s.x0, s.y0, fingers=s.fingers,
                                       direction="right" if dx > 0 else "left", x2=s.x, y2=s.y, at=s.start))
                elif abs(dy) >= SWIPE_MIN_Y:
                    out.append(Gesture("swipe", s.x0, s.y0, fingers=s.fingers,
                                       direction="down" if dy > 0 else "up", x2=s.x, y2=s.y, at=s.start))
            return out
        if now - s.start > TAP_MAX_S:
            return out
        p = self._tap
        if p and p.fingers == s.fingers and p.count < 3 and math.hypot(s.x0 - p.x, s.y0 - p.y) <= TAP_NEAR:
            p.count += 1
        else:
            out += self._flush_tap()
            p = self._tap = Gesture("tap", s.x0, s.y0, fingers=s.fingers, at=s.start)
        self._tap_end = now
        if p.count == 3:  # nothing can follow a triple tap, report it at once
            out += self._flush_tap()
        return out


def gestures(dev=None) -> Iterator[Gesture]:
    """Yield Gestures from the touch device forever (blocking).

    Times are the kernel's event timestamps (wall clock), so a gesture's `at` is when it
    really happened even if the caller was busy and reads it late.
    """
    import select
    import time

    from .touch import ABS_MT_POSITION_X, ABS_MT_POSITION_Y, EV_ABS, TouchMapper, find_touch_device

    dev = dev or find_touch_device()
    caps = dict(dev.capabilities(absinfo=True)[EV_ABS])
    mapper = TouchMapper(caps[ABS_MT_POSITION_X].max, caps[ABS_MT_POSITION_Y].max)
    rec = GestureRecognizer()
    while True:
        ready, _, _ = select.select([dev.fd], [], [], 0.03)
        if ready:
            for ev in dev.read():
                for t in mapper.feed(ev.type, ev.code, ev.value):
                    yield from rec.feed(t, ev.timestamp())
        yield from rec.tick(time.time())


def describe(g: Gesture) -> str:
    who = f"{g.fingers} fingers " if g.fingers > 1 else ""
    if g.kind == "tap":
        n = {1: "tap", 2: "double tap", 3: "triple tap"}[g.count]
        return f"{who}{n} @ {g.x:.0f},{g.y:.0f}"
    if g.kind == "long_press":
        return f"{who}long press @ {g.x:.0f},{g.y:.0f}"
    if g.kind == "swipe":
        return f"{who}swipe {g.direction} {g.x:.0f}->{g.x2:.0f}"
    return f"{who}drag {g.phase} @ {g.x2:.0f},{g.y2:.0f}"


if __name__ == "__main__":
    for g in gestures():
        print(describe(g), flush=True)
