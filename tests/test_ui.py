import datetime

from muiboard import scene
from muiboard.gestures import Gesture
from muiboard.ui import ASK_S, BAR_BACK_S, IDLE_BACK_S, Ui

HOME = {"zones": [
    {"id": "og", "name": "Obergeschoss", "rooms": [
        {"id": "schlaf", "label": "Schlafzimmer", "short": "Schlaf", "icon": "bed", "light": True, "cover": True,
         "climate": {"modes": ["off", "auto", "heat", "boost"], "step": 0.5, "min": 5, "max": 30.5}},
        {"id": "bad_og", "label": "Bad OG", "short": "Bad", "icon": "tub", "light": False, "cover": False},
    ]},
    {"id": "eg", "name": "Erdgeschoss", "rooms": [
        {"id": "kueche", "label": "Küche", "short": "Küche", "icon": "pot", "light": True, "cover": True},
    ]},
    {"id": "wing", "name": "Anbau", "rooms": [
        {"id": "garage", "label": "Garage", "short": "Garage", "icon": "car", "light": True, "cover": False,
         "gate": True},
    ]},
    {"id": "garden", "name": "Garten", "rooms": [
        {"id": "sauna", "label": "Sauna", "short": "Sauna", "icon": "steam", "light": True, "cover": False,
         "climate": {"modes": ["off", "heat"], "step": 1, "min": 40, "max": 110, "confirm": True}},
    ]},
]}
STATES = {"rooms": {"schlaf": {"light": False, "cover": 30, "temp": 18.2,
                               "climate": {"mode": "auto", "target": 18.0, "current": 18.9, "heating": False}},
                    "kueche": {"light": True, "cover": 100, "temp": 21.0},
                    "garage": {"light": True, "gate": "closed"}, "sauna": {"light": False,
                              "climate": {"mode": "off", "target": 90, "current": 9, "heating": False}}},
          "weather": {"condition": "rainy", "temp": 5.4}, "night": False,
          "forecast": [{"wd": 3, "condition": "cloudy", "hi": 8, "lo": 2},
                       {"wd": 4, "condition": "sunny", "hi": 10, "lo": 1}]}


def tap(x, y):
    return Gesture("tap", x, y), "tap"


def hold(x, y):
    return Gesture("long_press", x, y), "long_press"


def ui():
    u = Ui()
    u.set_home(HOME)
    u.set_states(STATES)
    return u


def test_house_taps_open_zones_sky_opens_weather():
    u = ui()
    assert u.gesture(*tap(55, 10), now=0) == (True, [])  # upper floor of the main house
    assert (u.screen, u.zone) == ("zone", "og")
    u.go_home()
    assert u.gesture(*tap(55, 28), now=0)[0] and u.zone == "eg"
    u.go_home()
    assert u.gesture(*tap(110, 28), now=0)[0] and u.zone == "garden"  # sauna hut
    u.go_home()
    assert u.gesture(*tap(150, 10), now=0) == (True, [])  # sky / clouds: the forecast
    assert u.screen == "weather"
    assert u.gesture(*tap(80, 10), now=1) == (True, []) and u.screen == "house"
    assert u.gesture(Gesture("swipe", 50, 16, direction="right"), "swipe_right", now=0) == (False, [])


def test_zone_tap_opens_room_and_swipes_go_back():
    u = ui()
    u.gesture(*tap(55, 10), now=0)
    u.gesture(*tap(10, 20), now=1)  # first of two rooms
    assert (u.screen, u.room) == ("room", "schlaf")
    assert u.gesture(Gesture("swipe", 80, 25, direction="up"), "swipe_up", now=2) == (True, [])
    assert (u.screen, u.room) == ("zone", None)
    u.gesture(*tap(150, 20), now=3)
    assert u.room == "bad_og"
    u.gesture(Gesture("swipe", 80, 5, direction="down"), "swipe_down", now=4)
    assert u.screen == "house"


def test_room_light_toggle_is_optimistic_until_ha_confirms():
    u = ui()
    u.gesture(*tap(55, 10), now=0)
    u.gesture(*tap(10, 20), now=1)
    consumed, reqs = u.gesture(*tap(70, 10), now=2)
    assert consumed and reqs == [{"type": "room_action", "room": "schlaf", "what": "light_toggle"}]
    assert u.light_on("schlaf") is True  # shown on at once
    u.set_states({**STATES, "rooms": {**STATES["rooms"], "schlaf": {"light": True, "cover": 30}}})
    assert "schlaf" not in u.pending
    assert u.gesture(*tap(150, 15), now=4) == (True, [])  # thermometer: nothing


def test_shutter_tap_opens_or_closes_it():
    u = ui()
    u.gesture(*tap(55, 10), now=0)
    u.gesture(*tap(10, 20), now=1)
    u.set_states({**STATES, "rooms": {**STATES["rooms"], "schlaf": {"light": False, "cover": 40}}})
    assert u.gesture(*tap(115, 15), now=2) == (True, [
        {"type": "room_action", "room": "schlaf", "what": "cover_set", "value": 100}])  # half: open
    assert u.screen == "room" and u.cover_pos("schlaf") == 100
    assert u.gesture(*tap(115, 15), now=3)[1][0]["value"] == 0  # open: close


def test_shutter_long_press_opens_a_bar_and_the_bar_sets_the_position():
    u = ui()
    u.gesture(*tap(55, 10), now=0)
    u.gesture(*tap(10, 20), now=1)
    assert u.gesture(*hold(115, 15), now=2) == (True, [])
    assert u.screen == "bar"
    x = scene.BAR_X0 + (scene.BAR_X1 - scene.BAR_X0) * 0.7  # 70 % down = position 30
    assert u.gesture(*tap(x, 15), now=3)[1] == [
        {"type": "room_action", "room": "schlaf", "what": "cover_set", "value": 30}]
    assert u.cover_pos("schlaf") == 30
    assert u.gesture(*tap(2, 15), now=4)[1][0]["value"] == 100  # past the left end: open
    assert u.gesture(*tap(167, 15), now=5)[1][0]["value"] == 0  # past the right end: closed
    u.set_states({**STATES, "rooms": {**STATES["rooms"], "schlaf": {"light": False, "cover": 2}}})
    assert "schlaf" not in u.pending  # HA got there (close enough)
    u.tick(5 + BAR_BACK_S - 1)
    assert u.screen == "bar"
    u.tick(5 + BAR_BACK_S + 1)
    assert u.screen == "room"


def test_gate_needs_a_second_tap():
    u = ui()
    u.gesture(*tap(90, 25), now=0)
    u.gesture(*tap(10, 20), now=1)  # garage
    assert u.gesture(*tap(115, 15), now=2) == (True, [])
    assert u.ask[1] == "OPEN?"
    assert u.gesture(*tap(115, 15), now=3)[1] == [{"type": "room_action", "room": "garage", "what": "gate_toggle"}]
    assert u.ask is None
    u.gesture(*tap(115, 15), now=10)
    u.tick(10 + ASK_S + 1)
    assert u.ask is None  # too late: asks again
    assert u.gesture(*tap(115, 15), now=20)[1] == []
    u.set_states({**STATES, "rooms": {**STATES["rooms"], "garage": {"light": True, "gate": "open"}}})
    u.ask = None
    u.gesture(*tap(115, 15), now=30)
    assert u.ask[1] == "CLOSE?"
    assert u.garage_door() == "open"


def test_cat_starts_the_assistant():
    u = ui()
    assert u.gesture(*tap(94, 6), now=0) == (True, [{"type": "local", "action": "assist"}])
    assert u.screen == "house"
    assert u.gesture(*tap(90, 25), now=1)[0] and u.zone == "wing"  # garage below the cat


def test_rooms_without_shutter_show_no_window():
    with_window = scene.room("Bad", "tub", None, None, None, side="window")
    without = scene.room("Bad", "tub", None, None, None, side=None)
    assert with_window.crop((100, 2, 135, 31)).getbbox() is not None
    assert without.crop((100, 2, 135, 31)).getbbox() is None


def test_room_without_light_or_cover_sends_nothing():
    u = ui()
    u.gesture(*tap(55, 10), now=0)
    u.gesture(*tap(150, 20), now=1)  # Bad OG: no light, no cover
    assert u.gesture(*tap(70, 10), now=2) == (True, [])
    assert u.gesture(*tap(115, 15), now=3) == (True, [])


def test_idle_returns_to_house_and_empty_zones_do_not_open():
    u = ui()
    u.gesture(*tap(55, 10), now=0)
    u.tick(IDLE_BACK_S - 1)
    assert u.screen == "zone"
    u.tick(IDLE_BACK_S + 1)
    assert u.screen == "house"
    u.set_home({"zones": [{"id": "og", "name": "OG", "rooms": []}]})
    assert u.gesture(*tap(55, 10), now=0) == (True, []) and u.screen == "house"


def test_house_windows_follow_lights():
    u = ui()
    assert u._house_lit() == {"eg", "garage"}
    u.pending["sauna"] = {"light": True, "at": 0}
    assert "sauna" in u._house_lit()


def test_every_screen_renders():
    u = ui()
    for f in (0, 1):
        assert u.frame(f, "12:00").size == (scene.W, scene.H)
    u.gesture(*tap(55, 10), now=0)
    assert u.frame(0, "").size == (scene.W, scene.H)
    u.gesture(*tap(10, 20), now=1)
    assert u.frame(1, "").size == (scene.W, scene.H)
    u.gesture(*hold(115, 15), now=2)
    assert u.screen == "bar" and u.frame(0, "").getbbox() is not None
    u.set_states({"night": True})
    u.go_home()
    assert u.frame(0, "23:00").getbbox() is not None


def test_scene_helpers():
    assert scene.weather_kind("pouring") == "rain" and scene.weather_kind("sunny") == "sun"
    assert scene.weather_kind(None) == "clear" and scene.weather_kind("partlycloudy") == "cloudy"
    assert scene.clean("Gäste-Straße") == "GÄSTE-STRASSE"
    assert scene.fit("Schlafzimmer", 23) == "SCHLAF"
    for kind in scene.ICONS:
        assert scene.floor([("X", kind, True)]).getbbox() is not None


def test_heater_menu_collects_taps_then_sends_once():
    u = ui()
    u.gesture(*tap(55, 10), now=0)
    u.gesture(*tap(10, 20), now=1)
    assert u.gesture(*tap(150, 15), now=2) == (True, [])
    assert u.screen == "heat"
    for i in range(3):
        assert u.gesture(*tap(130, 12), now=3 + i * 0.3) == (True, [])  # + + +
    assert u.climate("schlaf")["target"] == 19.5
    assert u.tick(3.7) == []
    assert u.tick(6) == [{"type": "room_action", "room": "schlaf", "what": "climate_target", "value": 19.5}]
    u.gesture(*tap(30, 12), now=7)  # - then leave: sent at once
    assert u.gesture(Gesture("swipe", 80, 25, direction="up"), "swipe_up", now=7.2)[1] == [
        {"type": "room_action", "room": "schlaf", "what": "climate_target", "value": 19.0}]
    assert u.screen == "room"
    u.gesture(*tap(150, 15), now=8)
    assert u.gesture(*tap(10, 27), now=9)[1] == [  # first mode cell: off
        {"type": "room_action", "room": "schlaf", "what": "climate_mode", "value": "off"}]
    assert u.climate("schlaf")["mode"] == "off"
    assert u.gesture(*tap(130, 12), now=10) == (True, [])  # off: no +/-
    assert u.frame(0, "").getbbox() is not None


def test_sauna_needs_a_second_tap_to_heat():
    u = ui()
    u.gesture(*tap(110, 28), now=0)
    u.gesture(*tap(10, 20), now=1)
    u.gesture(*tap(150, 15), now=2)
    assert u.screen == "heat"
    assert u.gesture(*tap(150, 27), now=3) == (True, [])  # "heat" asks first
    assert u.ask == ("sauna", "heat", 3 + ASK_S)
    assert u.gesture(*tap(150, 27), now=4)[1] == [
        {"type": "room_action", "room": "sauna", "what": "climate_mode", "value": "heat"}]


def test_weather_screen_renders_forecast():
    u = ui()
    u.gesture(*tap(10, 3), now=0)
    assert u.screen == "weather" and u.frame(0, "").getbbox() is not None
    u.tick(16)
    assert u.screen == "house"
    assert scene.forecast([]).getbbox() is not None  # "no forecast" text


def test_pets_and_seasons():
    import datetime
    from muiboard.ui import easter, pet_today
    assert easter(2026) == datetime.date(2026, 4, 5) and easter(2027) == datetime.date(2027, 3, 28)
    d = datetime.date
    assert pet_today("dog", False, d(2026, 12, 24)) == "dog"
    assert pet_today("dog", True, d(2026, 12, 24)) == "santa"
    assert pet_today("dog", True, d(2026, 12, 27)) == "dog"
    assert pet_today("fish", True, d(2026, 10, 31)) == "pumpkin"
    assert pet_today("cat", True, d(2026, 4, 3)) == "bunny"  # Good Friday
    assert pet_today("cat", True, d(2026, 4, 7)) == "cat"
    assert pet_today("unicorn", False, d(2026, 1, 1)) == "cat"
    for pet in scene.PETS:
        for night in (False, True):
            assert scene.house(pet=pet, night=night).crop(scene.CAT_BOX).getbbox() is not None


def test_presence_shows_in_windows_door_and_rooms():
    u = ui()
    rooms = {**STATES["rooms"], "schlaf": {**STATES["rooms"]["schlaf"], "present": True},
             "kueche": {**STATES["rooms"]["kueche"], "present": False}}
    u.set_states({**STATES, "rooms": rooms})
    assert u._house_people() == {"og"}
    u.home["zones"][1]["rooms"].append({"id": "flur", "label": "Flur EG", "short": "Flur",
                                        "icon": "door", "light": False, "cover": False})
    u.set_states({**STATES, "rooms": {**rooms, "flur": {"present": True}, "garage": {"present": True},
                                      "sauna": {"present": True}}})
    assert u._house_people() == {"og", "door", "sauna"}  # the garage has no window
    empty = scene.house(people=set())
    full = scene.house(people={"og", "eg", "wing", "door", "sauna"})
    assert empty.tobytes() != full.tobytes()
    assert scene.room("Büro", "desk", None, None, None, side=None, someone=True).crop((18, 8, 25, 16)).getbbox()
    assert scene.floor([("Büro", "desk", None, True)]).tobytes() != scene.floor([("Büro", "desk", None)]).tobytes()


def test_room_shows_humidity():
    plain = scene.room("Bad", "tub", None, None, 21, side=None)
    humid = scene.room("Bad", "tub", None, None, 21, side=None, humidity=68)
    assert plain.tobytes() != humid.tobytes()
    u = ui()
    rooms = {**STATES["rooms"], "schlaf": {**STATES["rooms"]["schlaf"], "humidity": 55}}
    u.set_states({**STATES, "rooms": rooms})
    u.gesture(*tap(55, 10), now=0)
    u.gesture(*tap(10, 20), now=1)
    with_h = u.frame(0, "").tobytes()
    u.set_states(STATES)
    assert u.frame(0, "").tobytes() != with_h


def test_robot_drives_in_its_room_and_hides_when_docked():
    u = ui()
    assert u._house_robot(0) is None
    u.set_states({**STATES, "vacuum": {"state": "cleaning", "room": "schlaf"}})
    a, b = u._house_robot(0), u._house_robot(0.75)
    assert a[0] != b[0] and not a[1]  # wiggling on the lawn
    assert u.frame(0, "", now=0).crop((0, 26, 16, 31)).getbbox() is not None
    assert u.frame(0, "", now=0).tobytes() != u.frame(0, "", now=0.75).tobytes()
    u.gesture(*tap(55, 10), now=0)
    assert u._robot_in("schlaf") == "cleaning" and u._robot_in("bad_og") is None
    u.set_states({**STATES, "vacuum": {"state": "error", "room": None}})
    assert u._house_robot(0) == (0.5, True, False)  # error: standing, "!"
    u.set_states({**STATES, "vacuum": {"state": "docked", "room": "schlaf"}})
    assert u._house_robot(0) is None and u._robot_in("schlaf") is None


def test_bin_shows_the_day_before_until_noon_and_opens_the_bins():
    import datetime
    u = ui()
    u.set_states({**STATES, "trash": {"bio": "2026-12-17", "rest": "2026-12-17", "gelb": "2026-12-16",
                                      "papier": "2026-12-30"}})
    u.clock = lambda: datetime.datetime(2026, 12, 14, 18, 0)
    assert not u.trash_due()
    assert u.gesture(*tap(124, 26), now=0) == (True, []) and u.screen == "zone"  # no bin: the garden
    u.go_home()
    u.clock = lambda: datetime.datetime(2026, 12, 15, 18, 0)  # the evening before yellow
    assert u.bin_rows()["gelb"] == ("TOMORROW", True) and u.bin_rows()["bio"] == ("TH 17", False)
    assert u.frame(0, "").crop(scene.TRASH_BOX).getbbox() is not None
    assert u.gesture(*tap(124, 26), now=0) == (True, []) and u.screen == "bins"
    assert u.frame(0, "").getbbox() is not None
    u.go_home()
    u.clock = lambda: datetime.datetime(2026, 12, 16, 11, 0)
    assert u.bin_rows()["gelb"] == ("TODAY", True)
    u.clock = lambda: datetime.datetime(2026, 12, 16, 13, 0)  # after noon: picked up
    assert u.bin_rows()["gelb"] == ("TODAY", False)
    assert u.bin_rows()["bio"] == ("TOMORROW", True) and u.trash_due()


def test_cars_wallbox_solar_battery():
    u = ui()
    u.home["cars"] = [{"id": "car1", "shape": "sleek"}, {"id": "car2", "shape": "boxy"}]
    assert u.garage() == ([], None)
    u.set_states({**STATES, "cars": {"car1": False, "car2": True},
                  "wallbox": {"state": "charging", "car": "car2"}})
    assert u.garage() == (["boxy"], "charging")
    u.set_states({**STATES, "cars": {"car1": True, "car2": True},
                  "wallbox": {"state": "plugged", "car": "car2"}})
    assert u.garage() == (["boxy", "sleek"], "plugged")  # the plugged one by the wallbox
    u.set_states({**STATES, "cars": {"car1": True, "car2": False}, "wallbox": {"state": None}})
    assert u.garage() == (["sleek"], None)
    assert u.energy() == (None, None)
    u.set_states({**STATES, "energy": {"pv": 7500, "pv_max": 15000, "battery": 60, "battery_power": -900}})
    assert u.energy() == (0.5, (0.6, "charging"))
    u.set_states({**STATES, "energy": {"pv": 0, "battery": 20, "battery_power": 30}})
    assert u.energy() == (0.0, (0.2, None))
    assert u.frame(0, "").getbbox() is not None


def test_robot_drives_to_and_fro_on_the_room_page():
    from muiboard.ui import ROOM_LAP_S, back_and_forth
    assert back_and_forth(0, 10) == (0, True) and back_and_forth(15, 10) == (0.5, False)
    u = ui()
    u.set_states({**STATES, "vacuum": {"state": "cleaning", "room": "schlaf"}})
    u.gesture(*tap(55, 10), now=0)
    u.gesture(*tap(10, 20), now=1)
    a = u.frame(0, "", now=0).tobytes()
    assert u.frame(0, "", now=ROOM_LAP_S / 2).tobytes() != a  # moved
    assert u._room_robot("schlaf", ROOM_LAP_S * 1.5)[2] is False  # on its way back
    assert u._room_robot("bad_og", 0) is None
    u.set_states({**STATES, "vacuum": {"state": "paused", "room": "schlaf"}})
    assert u._room_robot("schlaf", 3) == ("paused", 0.5, False)


def test_music_widget_opens_media_controls():
    u = ui()
    u.gesture(*tap(55, 28), now=0)  # EG
    u.gesture(*tap(10, 20), now=1)  # Küche
    assert u.gesture(*tap(20, 20), now=2) == (True, []) and u.screen == "room"  # nothing plays
    rooms = {**STATES["rooms"], "kueche": {**STATES["rooms"]["kueche"], "media": {
        "state": "playing", "title": "Mix", "artist": "Radio", "volume": 0.2}}}
    u.set_states({**STATES, "rooms": rooms})
    assert u.gesture(*tap(20, 20), now=3)[1] == [  # tap: play/pause right there
        {"type": "room_action", "room": "kueche", "what": "media", "value": "play_pause"}]
    assert u.screen == "room" and u.media("kueche")["state"] == "paused"
    u.pending.clear()
    assert u.gesture(*hold(20, 20), now=3) == (True, []) and u.screen == "media"  # long: controls
    assert u.gesture(*tap(84, 24), now=4)[1] == [
        {"type": "room_action", "room": "kueche", "what": "media", "value": "play_pause"}]
    assert u.media("kueche")["state"] == "paused"  # at once
    assert u.gesture(*tap(160, 24), now=5)[1] == [
        {"type": "room_action", "room": "kueche", "what": "media_volume", "value": 0.25}]
    assert u.gesture(*tap(120, 24), now=6)[1][0]["value"] == "next"
    assert u.gesture(*tap(84, 5), now=7) == (True, [])  # the title: nothing
    assert u.frame(0, "").getbbox() is not None
    rooms["kueche"]["media"] = {"state": "paused", "title": "Mix", "artist": "Radio", "volume": 0.25}
    u.set_states({**STATES, "rooms": rooms})
    assert "kueche" not in u.pending
    rooms["kueche"]["media"] = {"state": "idle"}
    u.set_states({**STATES, "rooms": rooms})
    u.frame(0, "")
    assert u.screen == "room"  # stopped: back to the room


def test_messages_wrap_onto_four_lines():
    from muiboard import scene
    lines = scene.wrap("Essen ist fertig! Kommt bitte runter, es gibt Pfannkuchen mit Apfelmus und Zimt.", 164, 4)
    assert 1 < len(lines) <= 4 and all(scene.text_w(l) <= 164 for l in lines)
    assert lines[0].startswith("ESSEN IST FERTIG!")
    assert len(scene.wrap("wort " * 100, 164, 4)) == 4
    assert scene.message("Hallo").getbbox() is not None and scene.message("").getbbox() is None


def test_long_press_beside_the_controls_keeps_its_action():
    u = ui()
    u.gesture(*tap(55, 10), now=0)
    u.gesture(*tap(10, 20), now=1)
    assert u.gesture(*hold(5, 5), now=2) == (False, [])  # nothing there: "stop" runs
    assert u.gesture(*hold(60, 15), now=3)[1][0]["what"] == "light_toggle"  # the lamp: on/off


def _lamp_ui(n=3):
    import copy
    home = copy.deepcopy(HOME)
    room = home["zones"][0]["rooms"][0]  # schlaf
    room["lamps"] = [{"id": f"light.l{i}", "name": f"Lampe {i}", "dim": i == 0} for i in range(n)]
    u = Ui()
    u.set_home(home)
    states = copy.deepcopy(STATES)
    states["rooms"]["schlaf"]["lamps"] = {f"light.l{i}": {"on": i == 1, "b": 80 if i == 1 else None}
                                         for i in range(n)}
    u.set_states(states)
    u.gesture(*tap(55, 10), now=0)
    u.gesture(*tap(10, 20), now=1)
    assert u.room == "schlaf"
    return u, states


def test_light_long_press_lists_lamps_tap_switches_one():
    u, states = _lamp_ui()
    assert u.gesture(*tap(60, 15), now=2)[1][0]["what"] == "light_toggle"  # tap: all lamps
    assert u.gesture(*hold(60, 15), now=3) == (True, []) and u.screen == "lamps"
    x, y = scene.LAMP_CW * 1 + 5, 3  # second cell: Lampe 1 (on)
    assert u.gesture(*tap(x, y), now=4)[1] == [
        {"type": "room_action", "room": "schlaf", "what": "lamp_toggle", "value": "light.l1"}]
    assert u.lamps("schlaf")[1]["on"] is False  # at once
    states["rooms"]["schlaf"]["lamps"]["light.l1"] = {"on": False, "b": None}
    u.set_states(states)
    assert "schlaf" not in u.pending or "lamps" not in u.pending["schlaf"]
    assert u.frame(0, "").getbbox() is not None
    assert u.gesture(*hold(x, y), now=5)[1][0]["what"] == "lamp_toggle"  # not dimmable: just on/off
    assert u.screen == "lamps"
    u.gesture(Gesture("swipe_up", 80, 15), "swipe_up", now=6)
    assert u.screen == "room"


def test_long_press_on_a_dimmable_lamp_opens_its_dimmer():
    u, states = _lamp_ui()
    u.gesture(*hold(60, 15), now=2)
    assert u.gesture(*hold(5, 3), now=3) == (True, []) and (u.screen, u.lamp) == ("dim", "light.l0")
    x = scene.BAR_X0 + (scene.BAR_X1 - scene.BAR_X0) * 0.4
    assert u.gesture(*tap(x, 15), now=4)[1] == [{"type": "room_action", "room": "schlaf",
                                                 "what": "lamp_brightness", "value": {"id": "light.l0", "b": 40}}]
    assert u.lamps("schlaf")[0]["on"] and u.lamps("schlaf")[0]["b"] == 40
    assert u.frame(0, "").getbbox() is not None
    assert u.gesture(*tap(2, 15), now=5)[1][0]["value"]["b"] == 0  # the left end: off
    u.tick(5 + BAR_BACK_S + 1)
    assert u.screen == "lamps"


def test_many_lamps_get_pages():
    u, _ = _lamp_ui(15)
    u.gesture(*hold(60, 15), now=2)
    last = scene.LAMPS_PER_PAGE - 1
    x, y = (last % scene.LAMP_COLS) * scene.LAMP_CW + 5, (last // scene.LAMP_COLS) * scene.LAMP_RH + 3
    assert u.gesture(*tap(x, y), now=3) == (True, []) and u.lamp_page == 1  # "MEHR 1/2"
    assert u.gesture(*tap(5, 3), now=4)[1][0]["value"] == f"light.l{last}"  # first lamp of page 2
    u.frame(0, "")


def test_words_follow_home_assistants_language():
    from muiboard import i18n
    u = ui()
    assert i18n.lang() == "en"  # no language sent: English
    u.set_home({**HOME, "lang": "de-CH"})
    u.set_states({**STATES, "trash": {"gelb": "2026-12-04"}})
    u.clock = lambda: __import__("datetime").datetime(2026, 12, 3, 18)
    assert u.bin_rows()["gelb"] == ("MORGEN", True)
    assert i18n.t("closed") == "ZU" and i18n.weekday(2) == "MI"
    u.set_home({**HOME, "lang": "fr"})
    assert i18n.t("closed") == "CLOSED"  # unknown language: English
    for lang in i18n.STRINGS.values():  # every word can be drawn
        assert set(i18n.STRINGS["en"]) == set(lang)
        for v in lang.values():
            for w in (v if isinstance(v, tuple) else (v.format(10),)):
                assert scene.clean(w) == w, w
    u.set_home(HOME)


def test_garage_door_hides_the_cars_and_flashes_while_charging():
    u = ui()
    u.home["cars"] = [{"id": "car1", "shape": "sleek"}]
    rooms = {**STATES["rooms"], "garage": {"light": False, "gate": "closed"}}
    u.set_states({**STATES, "rooms": rooms, "cars": {"car1": True}, "wallbox": {"state": "charging", "car": "car1"}})
    assert u.garage_door() == "closed"
    a, b = u.frame(0, ""), u.frame(1, "")
    assert a.crop((84, 24, 94, 31)).tobytes() != b.crop((84, 24, 94, 31)).tobytes()  # the flash blinks
    rooms["garage"]["gate"] = "open"
    u.set_states({**STATES, "rooms": rooms, "cars": {"car1": True}, "wallbox": {"state": "charging", "car": "car1"}})
    assert u.frame(0, "").crop((77, 23, 80, 27)).getbbox() is not None  # wallbox and cable show


def test_battery_tap_shows_its_stats():
    u = ui()
    assert u.gesture(*tap(34, 26), now=0) == (True, []) and u.screen == "zone"  # no battery: the garden
    u.go_home()
    u.set_states({**STATES, "energy": {"pv": 0, "pv_max": 10000, "battery": 64, "battery_power": -1500}})
    assert u.gesture(*tap(34, 26), now=1) == (True, []) and u.screen == "battery"
    assert u.frame(0, "").getbbox() is not None
    u.tick(1 + 16)
    assert u.screen == "house"
    from muiboard import scene as sc
    assert sc.fmt_power(-1500) == "1.5 KW" and sc.fmt_power(420) == "420 W"


def test_washer_on_the_house_until_the_bin_comes():
    from muiboard import scene
    u = Ui(clock=lambda: datetime.datetime(2026, 5, 4, 12, 0))
    u.set_home({"zones": []})
    assert u.washer() is None
    u.set_states({"washer": {"state": "run", "left": 63}})
    assert u.washer() == ("run", 63)
    with_washer = u.frame(0, "12:00", today=datetime.date(2026, 5, 4), now=0.0)
    u.set_states({"washer": {"state": "off"}})
    without = u.frame(0, "12:00", today=datetime.date(2026, 5, 4), now=0.0)
    assert with_washer.tobytes() != without.tobytes()
    # the bin takes the spot: same picture with or without the washer
    bin_only = scene.house(trash=True)
    assert scene.house(trash=True, washer=("run", 63)).tobytes() == bin_only.tobytes()
    assert scene.house(washer=("done", None)).tobytes() != scene.house().tobytes()


def test_room_appliance_tap_toggles_coffee():
    u = Ui(clock=lambda: datetime.datetime(2026, 5, 4, 8, 0))
    u.set_home({"zones": [{"id": "eg", "name": "EG", "rooms": [
        {"id": "kitchen", "label": "Kitchen", "icon": "pot", "light": True,
         "appliance": {"icon": "coffee"}}]}]})
    u.set_states({"rooms": {"kitchen": {"light": False, "appliance": False}}})
    u.screen, u.zone, u.room = "room", "eg", "kitchen"
    off = u.frame(0, "08:00", now=0.0)
    x0, y0, x1, y1 = scene.ROOM_APPLIANCE_BOX
    consumed, req = u.gesture(Gesture("tap", (x0 + x1) / 2, 20), "tap", now=1.0)
    assert consumed and req == [{"type": "room_action", "room": "kitchen", "what": "appliance_toggle"}]
    assert u.appliance_on("kitchen") is True  # right away, before HA reports back
    assert u.frame(0, "08:00", now=1.0).tobytes() != off.tobytes()
    u.set_states({"rooms": {"kitchen": {"light": False, "appliance": True}}})
    assert "appliance" not in u.pending.get("kitchen", {})
    # the lamp keeps its spot; without an appliance the same tap goes to the lamp
    assert scene.room_hit(70, 20, True) == "light"
    assert scene.room_hit(x0 + 2, 20, False) == "light"


def test_tap_on_the_solar_roof_opens_its_page():
    u = Ui(clock=lambda: datetime.datetime(2026, 6, 4, 13, 20))
    u.set_home({"zones": []})
    hours = [None] * 5 + [0, 200, 900, 1800, 2600, 3300, 3800, 4000, 3500] + [None] * 10
    u.set_states({"energy": {"pv": 3500, "pv_max": 10000, "hours": hours, "today_kwh": 23.1}})
    x0, y0, x1, y1 = scene.SOLAR_BOX
    assert u.gesture(Gesture("tap", (x0 + x1) / 2, (y0 + y1) / 2), "tap", now=0) == (True, [])
    assert u.screen == "solar"
    a, b = u.frame(0, "13:20", now=0.0), u.frame(1, "13:20", now=0.0)
    assert a.tobytes() != b.tobytes()  # the current hour blinks
    u.gesture(Gesture("tap", 80, 16), "tap", now=1)
    assert u.screen == "house"


def test_no_solar_no_roof_page():
    u = Ui(clock=lambda: datetime.datetime(2026, 6, 4, 13, 20))
    u.set_home({"zones": []})
    x0, y0, x1, y1 = scene.SOLAR_BOX
    u.gesture(Gesture("tap", (x0 + x1) / 2, (y0 + y1) / 2), "tap", now=0)
    assert u.screen != "solar"


def test_battery_arrow_points_into_it_while_charging():
    up = scene.house(battery=(0.5, "discharging"))
    down = scene.house(battery=(0.5, "charging"))
    px_up, px_down = up.load(), down.load()
    bx, by = 32, 21
    # the wide end of the triangle is away from the tip: charging wide on top (y by-5),
    # tip below it; discharging wide at the bottom (y by-3), tip on top
    assert px_down[bx, by - 5] and not px_down[bx, by - 3]
    assert px_up[bx, by - 3] and not px_up[bx, by - 5]
