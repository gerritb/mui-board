from muiboard.gestures import LONG_PRESS_S, TAP_WINDOW_S, GestureRecognizer
from muiboard.touch import Touch


class Clock:
    """Feeds touches into a recognizer at given times and ticks every 10 ms in between."""

    def __init__(self):
        self.r = GestureRecognizer()
        self.now = 0.0
        self.out = []

    def wait(self, s):
        end = self.now + s
        while self.now < end:
            self.now = round(self.now + 0.01, 3)
            self.out += self.r.tick(self.now)

    def touch(self, kind, x, y, slot=0):
        self.out += self.r.feed(Touch(kind, slot, x, y), self.now)

    def tap(self, x, y, hold=0.08):
        self.touch("down", x, y)
        self.wait(hold)
        self.touch("up", x, y)

    def kinds(self):
        return [g.kind for g in self.out if g.kind != "drag"]


def test_single_tap_reported_after_window_with_position():
    c = Clock()
    c.tap(100, 10)
    assert c.out == []  # could still become a double tap
    c.wait(TAP_WINDOW_S + 0.05)
    assert len(c.out) == 1
    g = c.out[0]
    assert (g.kind, g.count, g.fingers, round(g.x), round(g.y)) == ("tap", 1, 1, 100, 10)


def test_double_and_triple_tap():
    c = Clock()
    c.tap(50, 16)
    c.wait(0.15)
    c.tap(52, 15)
    c.wait(TAP_WINDOW_S + 0.05)
    assert [(g.kind, g.count) for g in c.out] == [("tap", 2)]

    c = Clock()
    for _ in range(3):
        c.tap(50, 16)
        c.wait(0.1)
    assert [(g.kind, g.count) for g in c.out] == [("tap", 3)]  # reported at once


def test_taps_far_apart_are_separate():
    c = Clock()
    c.tap(10, 16)
    c.wait(0.1)
    c.tap(150, 16)
    c.wait(TAP_WINDOW_S + 0.05)
    assert [(g.kind, g.count, round(g.x)) for g in c.out] == [("tap", 1, 10), ("tap", 1, 150)]


def test_long_press_fires_while_held_and_no_tap_after():
    c = Clock()
    c.touch("down", 80, 20)
    c.wait(LONG_PRESS_S + 0.02)
    assert c.kinds() == ["long_press"]
    c.wait(1.0)
    c.touch("up", 80, 20)
    c.wait(TAP_WINDOW_S + 0.05)
    assert c.kinds() == ["long_press"]


def test_swipe_right_and_left_with_drag_phases():
    c = Clock()
    c.touch("down", 20, 16)
    for x in range(30, 121, 10):
        c.wait(0.02)
        c.touch("move", x, 17)
    c.touch("up", 120, 17)
    swipe = [g for g in c.out if g.kind == "swipe"]
    assert [(g.direction, round(g.x), round(g.x2)) for g in swipe] == [("right", 20, 120)]
    phases = [g.phase for g in c.out if g.kind == "drag"]
    assert phases[0] == "start" and phases[-1] == "end" and "move" in phases

    c = Clock()
    c.touch("down", 140, 16)
    c.wait(0.05)
    c.touch("move", 60, 16)
    c.touch("up", 60, 16)
    assert [g.direction for g in c.out if g.kind == "swipe"] == ["left"]


def test_swipe_up_down_on_the_short_axis():
    c = Clock()
    c.touch("down", 80, 28)
    c.wait(0.05)
    c.touch("move", 82, 8)
    c.touch("up", 82, 6)
    assert [g.direction for g in c.out if g.kind == "swipe"] == ["up"]


def test_slow_movement_is_drag_only():
    c = Clock()
    c.touch("down", 20, 16)
    for x in range(30, 121, 10):
        c.wait(0.15)
        c.touch("move", x, 16)
    c.touch("up", 120, 16)
    assert c.kinds() == []
    assert c.out[-1].phase == "end" and round(c.out[-1].x2) == 120


def test_two_finger_tap():
    c = Clock()
    c.touch("down", 60, 16, slot=0)
    c.touch("down", 100, 16, slot=1)
    c.wait(0.08)
    c.touch("up", 100, 16, slot=1)
    c.touch("up", 60, 16, slot=0)
    c.wait(TAP_WINDOW_S + 0.05)
    assert [(g.kind, g.fingers) for g in c.out] == [("tap", 2)]


def test_tap_then_long_press_reports_tap_first():
    c = Clock()
    c.tap(80, 16)
    c.wait(0.1)
    c.touch("down", 80, 16)
    c.wait(LONG_PRESS_S + 0.02)
    assert [(g.kind, g.count) for g in c.out] == [("tap", 1), ("long_press", 1)]


def test_multi_finger_swipes_report_finger_count():
    for n in (2, 3):
        c = Clock()
        for i in range(n):
            c.touch("down", 100 + 8 * i, 16, slot=i)
        for step in range(1, 6):
            c.wait(0.03)
            for i in range(n):
                c.touch("move", 100 + 8 * i - 15 * step, 16, slot=i)
        for i in range(n):
            c.touch("up", 25 + 8 * i, 16, slot=i)
        assert [(g.direction, g.fingers) for g in c.out if g.kind == "swipe"] == [("left", n)]


def test_finger_landing_mid_swipe_does_not_raise_count():
    c = Clock()
    for i in range(3):
        c.touch("down", 100 + 8 * i, 16, slot=i)
    c.wait(0.03)
    for i in range(3):
        c.touch("move", 80 + 8 * i, 16, slot=i)  # moving now: count locked at 3
    c.touch("down", 120, 30, slot=3)  # palm brushes the wood
    c.wait(0.03)
    c.touch("move", 40, 16, slot=0)
    for i in (3, 0, 1, 2):
        c.touch("up", 40, 16, slot=i)
    assert [(g.direction, g.fingers) for g in c.out if g.kind == "swipe"] == [("left", 3)]


def test_gestures_carry_their_start_time():
    c = Clock()
    c.wait(1.0)
    c.tap(80, 16)
    c.wait(TAP_WINDOW_S + 0.05)
    assert c.out[0].at == 1.0


def test_four_or_more_fingers_are_ignored():
    c = Clock()
    for i in range(4):
        c.touch("down", 60 + 8 * i, 16, slot=i)
    c.wait(0.08)
    for i in range(4):
        c.touch("up", 60 + 8 * i, 16, slot=i)
    c.wait(TAP_WINDOW_S + 0.05)
    c.touch("down", 140, 16, slot=0)
    for i in range(1, 5):
        c.touch("down", 140 - 8 * i, 16, slot=i)
    c.wait(0.03)
    c.touch("move", 40, 16, slot=0)
    for i in range(5):
        c.touch("up", 40, 16, slot=i)
    assert c.out == []
