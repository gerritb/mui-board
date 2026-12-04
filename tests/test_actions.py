from muiboard.actions import (
    ACTIONS,
    DEFAULT_ACTIONS,
    GESTURES,
    AssistState,
    clean_actions,
    gesture_id,
    plan,
)
from muiboard.gestures import Gesture


def test_gesture_names():
    assert len(GESTURES) == 24 and len(set(GESTURES)) == 24
    assert GESTURES[0] == "tap" and "2f_swipe_up" in GESTURES and "3f_triple_tap" in GESTURES
    assert gesture_id(Gesture("tap", 1, 1, count=2)) == "double_tap"
    assert gesture_id(Gesture("swipe", 1, 1, fingers=2, direction="up")) == "2f_swipe_up"
    assert gesture_id(Gesture("long_press", 1, 1, fingers=3)) == "3f_long_press"
    assert gesture_id(Gesture("drag", 1, 1, phase="move")) is None
    assert set(DEFAULT_ACTIONS) <= set(GESTURES) and set(DEFAULT_ACTIONS.values()) <= set(ACTIONS)


def test_clean_actions_drops_unknown_and_none():
    assert clean_actions({"tap": "assist", "4f_tap": "assist", "swipe_up": "explode", "swipe_down": "none"}) == {
        "tap": "assist"}


def test_assist_starts_stops_or_silences_timer():
    st = AssistState()
    assert plan("assist", st) == [("lva", "start_listening")]
    st.update("wake_word_detected", {})
    assert plan("assist", st) == [("lva", "stop_pipeline")]
    st.update("idle", {})
    st.update("timer_ringing", {"id": "1"})
    assert plan("assist", st) == [("lva", "stop_timer_ringing")]
    st.update("idle", {})
    assert plan("assist", st) == [("lva", "start_listening")]


def test_stop_prefers_timer_then_reply_then_music():
    st = AssistState(timer_ringing=True, busy=True)
    assert plan("stop", st) == [("lva", "stop_timer_ringing")]
    st.timer_ringing = False
    assert plan("stop", st) == [("lva", "stop_pipeline")]
    st.busy = False
    assert plan("stop", st) == [("lva", "stop_media_player")]


def test_mute_toggle_follows_state_and_snapshot():
    st = AssistState()
    st.update("snapshot", {"muted": True, "volume": 0.4, "ha_connected": True})
    assert (st.volume, st.ha_connected) == (0.4, True)
    assert plan("mute_toggle", st) == [("lva", "unmute_mic")]
    st.update("muted", {"muted": False})
    assert plan("mute_toggle", st) == [("lva", "mute_mic")]


def test_every_action_plans_something_except_none():
    st = AssistState()
    for a in ACTIONS:
        assert bool(plan(a, st)) == (a != "none"), a
