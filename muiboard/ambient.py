"""When the display is dark (quiet hours) and how bright it is (the room's light)."""

from __future__ import annotations

import math
from typing import Optional

DARK_LUX, BRIGHT_LUX = 5.0, 3000.0  # at or below DARK_LUX the glow; at BRIGHT_LUX as bright as set
GAMMA = 2.0  # the eye: indoor light stays well below the top
LOWEST = 3  # % at night (the panel is still readable, but no lamp in the dark kitchen)
LIT_SHARE = 0.8  # the room's lamps are on: at least this share of the set brightness


def minutes(hhmm: Optional[str]) -> Optional[int]:
    """'22:30' or '22:30:00' -> minutes after midnight; None for empty or broken values."""
    try:
        h, m = str(hhmm).split(":")[:2]
        return int(h) * 60 + int(m)
    except (ValueError, TypeError):
        return None


def quiet(now_min: int, start: Optional[str], end: Optional[str]) -> bool:
    """Inside the quiet hours [start, end), which may run past midnight."""
    a, b = minutes(start), minutes(end)
    if a is None or b is None or a == b:
        return False
    return a <= now_min < b if a < b else (now_min >= a or now_min < b)


def brightness(lux: Optional[float], top: int, lit: bool = False) -> int:
    """The display's brightness for the room's light: from LOWEST in the dark up to `top`
    (the set brightness) in bright daylight, along a log scale with a gamma like the eye's.
    A window-side sensor reads ~800 lx on a grey day, ~200 lx under lamps.
    lit: the lamps of the board's room are on. Sensors by the window hardly see them,
    so the display stays near the set brightness while they are."""
    if lux is None:
        return top
    lo, hi = math.log(1 + DARK_LUX), math.log(1 + BRIGHT_LUX)
    f = max(0.0, min(1.0, (math.log(1 + max(0.0, lux)) - lo) / (hi - lo))) ** GAMMA
    b = max(1, min(top, round(LOWEST + (top - LOWEST) * f)))
    return max(b, round(top * LIT_SHARE)) if lit else b
