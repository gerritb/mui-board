"""Constants for the mui Board integration.

GESTURES / ACTIONS / DEFAULT_ACTIONS mirror muiboard/actions.py on the Board
(tests/test_ha_const.py keeps them in step).
"""

DOMAIN = "mui_board"
DEFAULT_PORT = 6056
EVENT_GESTURE = "mui_board_gesture"  # bus event: device_id, gesture, x, y, action

MAX_FINGERS = 3
_BASE = ["tap", "double_tap", "triple_tap", "long_press",
         "swipe_left", "swipe_right", "swipe_up", "swipe_down"]
GESTURES: list[str] = [("" if n == 1 else f"{n}f_") + b for n in range(1, MAX_FINGERS + 1) for b in _BASE]

ACTIONS: list[str] = [
    "none", "assist", "stop", "volume_up", "volume_down", "mute_toggle",
    "music_pause", "music_resume", "music_stop", "brightness_up", "brightness_down",
]

DEFAULT_ACTIONS: dict[str, str] = {
    "tap": "assist",
    "swipe_right": "volume_up",
    "swipe_left": "volume_down",
    "long_press": "stop",
}


def fingers_of(gesture: str) -> int:
    return int(gesture[0]) if gesture[0].isdigit() else 1
