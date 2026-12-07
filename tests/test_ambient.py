"""Quiet hours and the display's brightness from the room's light (muiboard/ambient.py)."""
from muiboard import ambient


def test_quiet_hours_over_midnight():
    q = ambient.quiet
    assert q(23 * 60, "22:00", "06:30") and q(3 * 60, "22:00:00", "06:30:00")
    assert not q(6 * 60 + 30, "22:00", "06:30") and not q(12 * 60, "22:00", "06:30")
    assert q(13 * 60, "12:00", "14:00") and not q(14 * 60, "12:00", "14:00")
    assert not q(0, None, "06:00") and not q(0, "", "") and not q(0, "07:00", "07:00")


def test_brightness_follows_the_light():
    b = ambient.brightness
    assert b(None, 60) == 60  # no sensor: as set
    assert b(0, 60) == ambient.LOWEST
    assert b(3000, 60) == 60 and b(10000, 60) == 60
    assert b(800, 38) < 30 and b(200, 38) < 20  # a grey day, lamps: clearly below the top
    assert ambient.LOWEST < b(10, 60) < b(100, 60) < 60
    assert b(0, 2) == 2  # never brighter than set


def test_lamps_on_keep_the_display_bright():
    b = ambient.brightness
    assert b(43, 38) < 10  # the window sensor hardly sees the kitchen lamps
    assert b(43, 38, lit=True) == round(38 * ambient.LIT_SHARE)
    assert b(3000, 38, lit=True) == 38  # daylight still goes to the top
    assert b(None, 38, lit=True) == 38
