from muiboard.touch import (
    ABS_MT_POSITION_X,
    ABS_MT_POSITION_Y,
    ABS_MT_SLOT,
    ABS_MT_TRACKING_ID,
    EV_ABS,
    EV_SYN,
    SYN_REPORT,
    TouchMapper,
)

MAX_X, MAX_Y = 30059, 5579  # what my Wacom controller reports


def syn():
    return (EV_SYN, SYN_REPORT, 0)


def feed(m, events):
    out = []
    for e in events:
        out += m.feed(*e)
    return out


def test_single_finger_down_move_up_and_scaling():
    m = TouchMapper(MAX_X, MAX_Y)
    t = feed(m, [
        (EV_ABS, ABS_MT_TRACKING_ID, 1), (EV_ABS, ABS_MT_POSITION_X, 0), (EV_ABS, ABS_MT_POSITION_Y, 0), syn(),
        (EV_ABS, ABS_MT_POSITION_X, MAX_X), (EV_ABS, ABS_MT_POSITION_Y, MAX_Y), syn(),
        (EV_ABS, ABS_MT_TRACKING_ID, -1), syn(),
    ])
    assert [x.kind for x in t] == ["down", "move", "up"]
    assert (t[0].x, t[0].y) == (0, 0)
    assert round(t[1].x) == 167 and round(t[1].y) == 31  # far corner maps to last pixel


def test_two_fingers_tracked_independently():
    m = TouchMapper(MAX_X, MAX_Y)
    t = feed(m, [
        (EV_ABS, ABS_MT_SLOT, 0), (EV_ABS, ABS_MT_TRACKING_ID, 5), (EV_ABS, ABS_MT_POSITION_X, 1000), (EV_ABS, ABS_MT_POSITION_Y, 100),
        (EV_ABS, ABS_MT_SLOT, 1), (EV_ABS, ABS_MT_TRACKING_ID, 6), (EV_ABS, ABS_MT_POSITION_X, 20000), (EV_ABS, ABS_MT_POSITION_Y, 5000),
        syn(),
        (EV_ABS, ABS_MT_SLOT, 0), (EV_ABS, ABS_MT_TRACKING_ID, -1), syn(),
    ])
    assert [(x.kind, x.slot) for x in t] == [("down", 0), ("down", 1), ("up", 0)]
    assert t[1].x > t[0].x


def test_no_output_without_syn():
    m = TouchMapper(MAX_X, MAX_Y)
    assert feed(m, [(EV_ABS, ABS_MT_TRACKING_ID, 1), (EV_ABS, ABS_MT_POSITION_X, 5)]) == []
