"""The HA integration's gesture/action lists must match the Board's (muiboard/actions.py)."""
import importlib.util
import json
import os

from muiboard import actions

HERE = os.path.dirname(os.path.abspath(__file__))
COMP = os.path.join(HERE, "..", "custom_components", "mui_board")


def _const():
    spec = importlib.util.spec_from_file_location("mui_board_const", os.path.join(COMP, "const.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_lists_match_board():
    c = _const()
    assert c.GESTURES == actions.GESTURES
    assert c.ACTIONS == list(actions.ACTIONS)
    assert c.DEFAULT_ACTIONS == actions.DEFAULT_ACTIONS
    assert c.MAX_FINGERS == actions.MAX_FINGERS


def test_strings_cover_everything():
    with open(os.path.join(COMP, "strings.json")) as f:
        s = json.load(f)
    assert set(s["device_automation"]["trigger_type"]) == set(actions.GESTURES)
    assert set(s["selector"]["action"]["options"]) == set(actions.ACTIONS)
    in_sections = {g for sec in s["options"]["step"]["gestures"]["sections"].values() for g in sec["data"]}
    assert in_sections == set(actions.GESTURES)
    with open(os.path.join(COMP, "translations", "en.json")) as f:
        assert json.load(f) == s
