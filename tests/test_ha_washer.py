import datetime
import importlib.util
import os

spec = importlib.util.spec_from_file_location(
    "naming", os.path.join(os.path.dirname(__file__), "..", "custom_components", "mui_board", "naming.py"))
naming = importlib.util.module_from_spec(spec)
spec.loader.exec_module(naming)


def test_pick_washer_by_id():
    ids = ["sensor.keller_waschmaschine_fertig_in", "sensor.keller_waschmaschine_status",
           "sensor.keller_waschmaschine_betriebszustand",
           "sensor.keller_waschmaschine_geschatzte_verbleibende_programmlaufzeit",
           "sensor.keller_waschmaschine_verbleibende_programmlaufzeit",
           "sensor.kuche_geschirrspuler_remaining_program_time", "sensor.dryer_operation_state"]
    assert naming.pick_washer(ids) == {"state": "sensor.keller_waschmaschine_betriebszustand",
                                       "remaining": "sensor.keller_waschmaschine_verbleibende_programmlaufzeit"}
    assert naming.pick_washer(["sensor.washer_operation_state", "sensor.washer_remaining_program_time"]) == {
        "state": "sensor.washer_operation_state", "remaining": "sensor.washer_remaining_program_time"}
    assert naming.pick_washer(["sensor.living_temperature"]) == {"state": "", "remaining": ""}


def test_washer_phase():
    assert naming.washer_phase("run", 40) == "run"
    assert naming.washer_phase("pause", 40) == "pause"
    assert naming.washer_phase("finished", 0) == "done"
    assert naming.washer_phase("inactive", None) is None
    assert naming.washer_phase("ready", 90) is None  # a program chosen, not started
    assert naming.washer_phase(None, 12) == "run"
    assert naming.washer_phase(None, 0) is None


def test_minutes_left():
    assert naming.minutes_left("1.05", "h", "duration") == 63
    assert naming.minutes_left("2700", "s", "duration") == 45
    assert naming.minutes_left("17", None, None) == 17
    assert naming.minutes_left("unavailable", "h", "duration") is None
    now = datetime.datetime(2026, 12, 4, 15, 0, tzinfo=datetime.timezone.utc)
    assert naming.minutes_left("2026-12-04T15:30:00+00:00", None, "timestamp", now) == 30
    assert naming.minutes_left("2026-12-04T14:30:00+00:00", None, "timestamp", now) == 0


def test_appliance_icon():
    assert naming.appliance_icon("switch.kueche_gaggia Gaggia") == "coffee"
    assert naming.appliance_icon("switch.kitchen_espresso") == "coffee"
    assert naming.appliance_icon("Kaffeemaschine") == "coffee"
    assert naming.appliance_icon("switch.living_tv_plug TV") is None
    assert naming.appliance_icon("switch.board_message") is None
