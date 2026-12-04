"""What a gesture does: gesture names, local actions, and the commands an action becomes.

Pure, so it can be tested without the Board. The service (muiboard.service) feeds it the
events of Linux Voice Assistant (peripheral API v1) and runs the commands it returns.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .gestures import MAX_FINGERS, Gesture

_BASE = ["tap", "double_tap", "triple_tap", "long_press",
         "swipe_left", "swipe_right", "swipe_up", "swipe_down"]

# "tap", "2f_swipe_up", ... in a stable order (HA shows them in this order)
GESTURES: list[str] = [("" if n == 1 else f"{n}f_") + b for n in range(1, MAX_FINGERS + 1) for b in _BASE]

# local action id -> label. Every gesture also goes to Home Assistant, whatever its action.
ACTIONS: dict[str, str] = {
    "none": "Nothing (Home Assistant only)",
    "assist": "Talk to the assistant / stop it",
    "stop": "Stop (reply, timer, music)",
    "volume_up": "Volume up",
    "volume_down": "Volume down",
    "mute_toggle": "Microphone mute on/off",
    "music_pause": "Pause music",
    "music_resume": "Resume music",
    "music_stop": "Stop music",
    "brightness_up": "Display brighter",
    "brightness_down": "Display darker",
}

DEFAULT_ACTIONS: dict[str, str] = {
    "tap": "assist",
    "swipe_right": "volume_up",
    "swipe_left": "volume_down",
    "long_press": "stop",
}


def gesture_id(g: Gesture) -> Optional[str]:
    """Name of a finished gesture, or None for drags (they have no name yet)."""
    if g.kind == "tap":
        base = {1: "tap", 2: "double_tap", 3: "triple_tap"}[g.count]
    elif g.kind == "long_press":
        base = "long_press"
    elif g.kind == "swipe":
        base = f"swipe_{g.direction}"
    else:
        return None
    return base if g.fingers == 1 else f"{g.fingers}f_{base}"


def clean_actions(actions: dict) -> dict[str, str]:
    """Keep only known gestures with known actions (config from HA or disk may be stale)."""
    return {g: a for g, a in actions.items() if g in GESTURES and a in ACTIONS and a != "none"}


@dataclass
class AssistState:
    """What LVA is doing, followed from its peripheral API v1 events."""

    busy: bool = False  # a conversation runs (wake word .. reply)
    timer_ringing: bool = False
    muted: bool = False
    volume: float = 1.0
    ha_connected: bool = False

    def update(self, event: str, data: dict) -> None:
        if event == "snapshot":
            self.muted = bool(data.get("muted", self.muted))
            self.volume = float(data.get("volume", self.volume))
            self.ha_connected = bool(data.get("ha_connected", self.ha_connected))
        elif event in ("wake_word_detected", "listening", "thinking", "tts_speaking"):
            self.busy = True
        elif event in ("idle", "pipeline_error"):
            self.busy = False
            if event == "idle":
                self.timer_ringing = False
        elif event == "timer_ringing":
            self.timer_ringing = True
        elif event == "timer_auto_stopped":
            self.timer_ringing = False
        elif event == "muted":
            self.muted = bool(data.get("muted"))
        elif event == "volume_changed":
            self.volume = float(data.get("volume", self.volume))
        elif event == "disconnected":
            self.ha_connected, self.busy = False, False
        elif event == "zeroconf" and data.get("status") == "connected":
            self.ha_connected = True


def plan(action: str, st: AssistState) -> list[tuple[str, str]]:
    """Commands for an action: ("lva", <v1 command>) or ("display", "brightness_up"/"_down")."""
    if action == "assist":
        if st.timer_ringing:
            return [("lva", "stop_timer_ringing")]
        return [("lva", "stop_pipeline" if st.busy else "start_listening")]
    if action == "stop":
        if st.timer_ringing:
            return [("lva", "stop_timer_ringing")]
        if st.busy:
            return [("lva", "stop_pipeline")]
        return [("lva", "stop_media_player")]
    if action == "mute_toggle":
        return [("lva", "unmute_mic" if st.muted else "mute_mic")]
    simple = {
        "volume_up": ("lva", "volume_up"),
        "volume_down": ("lva", "volume_down"),
        "music_pause": ("lva", "pause_media_player"),
        "music_resume": ("lva", "resume_media_player"),
        "music_stop": ("lva", "stop_media_player"),
        "brightness_up": ("display", "brightness_up"),
        "brightness_down": ("display", "brightness_down"),
    }
    return [simple[action]] if action in simple else []
