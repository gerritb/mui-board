import datetime
import importlib.util
import os
from zoneinfo import ZoneInfo

spec = importlib.util.spec_from_file_location(
    "energy", os.path.join(os.path.dirname(__file__), "..", "custom_components", "mui_board", "energy.py"))
energy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(energy)
TZ = ZoneInfo("Europe/Berlin")


def test_hourly_means_and_kwh():
    t0 = datetime.datetime(2026, 6, 4, 10, 0, tzinfo=TZ)
    rows = [{"start": (t0 + datetime.timedelta(minutes=5 * i)).timestamp(), "mean": 1200.0} for i in range(12)]
    rows += [{"start": t0 + datetime.timedelta(hours=1), "mean": 600.0},
             {"start": t0 + datetime.timedelta(hours=1, minutes=5), "mean": None}]
    hours, kwh = energy.hourly(rows, TZ)
    assert hours[10] == 1200 and hours[11] == 600 and hours[9] is None
    assert kwh == round(1.2 + 600 * 5 / 60 / 1000, 2)


def test_hourly_in_kw_and_no_negative():
    t0 = datetime.datetime(2026, 6, 4, 12, 0, tzinfo=TZ)
    hours, kwh = energy.hourly([{"start": t0, "mean": 2.5}, {"start": t0, "mean": -0.1}], TZ, 1000.0)
    assert hours[12] == 1250 and kwh > 0
