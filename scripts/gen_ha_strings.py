#!/usr/bin/env python3
# run with the project venv: .venv/bin/python scripts/gen_ha_strings.py
"""Generate custom_components/mui_board/strings.json + translations/en.json (gesture/action labels)."""
import json
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from muiboard.actions import ACTIONS, GESTURES  # noqa: E402

BASE = {"tap": "Tap", "double_tap": "Double tap", "triple_tap": "Triple tap", "long_press": "Long press",
        "swipe_left": "Swipe left", "swipe_right": "Swipe right", "swipe_up": "Swipe up", "swipe_down": "Swipe down"}


def label(g: str) -> str:
    if g[0].isdigit():
        n, base = g.split("_", 1)
        return f"{n[0]}-finger {BASE[base].lower()}"
    return BASE[g]


labels = {g: label(g) for g in GESTURES}
sections = {f"fingers_{n}": {"name": "1 finger" if n == 1 else f"{n} fingers",
                             "data": {g: labels[g] for g in GESTURES if (int(g[0]) if g[0].isdigit() else 1) == n}}
            for n in (1, 2, 3)}
strings = {
    "config": {
        "flow_title": "mui Board ({host})",
        "step": {
            "confirm": {"description": "Add the mui Board at {host}?"},
            "user": {"description": "Host of the mui Board service (port 6056).",
                     "data": {"host": "Host", "port": "Port"}},
        },
        "error": {"cannot_connect": "Can't reach the mui Board service at that address."},
        "abort": {"already_configured": "This mui Board is already set up.",
                  "no_mac": "The board didn't report its MAC address."},
    },
    "options": {"step": {
      "init": {"title": "mui Board", "menu_options": {"gestures": "Gestures", "house": "House on the display",
                                                     "lights": "Lamps per room",
                                                     "heaters": "Thermostats per room",
                                                     "appliances": "Appliance switch per room",
                                                     "thermometers": "Thermometers per room",
                                                     "humidity": "Humidity per room",
                                                     "presence": "Presence per room",
                                                     "music": "Music per room",
                                                     "vacuum": "Vacuum robot",
                                                     "cars": "Cars and wallbox",
                                                     "energy": "Solar and house battery",
                                                     "washer": "Washing machine",
                                                     "display": "Display"}},
      "house": {
        "title": "House on the display",
        "description": "Which areas belong to which part of the house picture. Tap a part on the "
                       "wood to see its rooms, tap a room for its light and shutter. Garage doors "
                       "and gates show as a gate and only move after a second, confirming tap. Areas "
                       "created later join their guessed part by themselves.",
        "data": {"og": "Upper floor (main house)", "eg": "Ground floor (main house)",
                 "wing": "Side wing (office, garage)", "garden": "Garden (sauna, shed)",
                 "weather": "Weather", "trash": "Waste collection calendar",
                 "pet": "Who sits on the garage roof",
                 "seasons": "Seasons: Easter bunny, Halloween pumpkin, Santa (Dec 23-26)"},
        "data_description": {"pet": "Tap it to talk to the assistant.",
                             "trash": "A bin shows by the shed from the day before a pickup until "
                                      "noon; tap it for which bins and when the next pickups are.",
                             "seasons": "Bunny from Good Friday to Easter Monday, pumpkin Oct 24-31."},
      },
      "lights": {
        "title": "Lamps per room",
        "description": "Which lamps a tap on a room's light switches. Each room starts with the "
                       "lights its area has in Home Assistant; add lamps from other areas or smart "
                       "plugs (switches) here, or take some out.",
      },
      "heaters": {
        "title": "Thermostats per room",
        "description": "The heater (thermostat) of each room: tap the temperature on a room for its "
                       "target and mode. Each room starts with the first thermostat of its area; "
                       "clear a field for none.",
      },
      "appliances": {
        "title": "Appliance switch per room",
        "description": "A switch shown in the room view between the lamp and the window: tap it "
                       "to switch it. A coffee machine (found by name, e.g. Gaggia, Jura, Kaffee) "
                       "is drawn as one, anything else as a plug. Clear a field for none.",
      },
      "thermometers": {
        "title": "Thermometers per room",
        "description": "Where a room's temperature comes from: a temperature sensor, or a "
                       "thermostat (what it measures). Rooms with a thermostat use it unless you "
                       "pick another; others use their area's temperature sensor. Clear for none.",
      },
      "humidity": {
        "title": "Humidity per room",
        "description": "The humidity sensor of each room, shown under its temperature. Each room "
                       "starts with its area's humidity sensor; clear a field for none.",
      },
      "presence": {
        "title": "Presence per room",
        "description": "Sensors that tell someone is in the room; it shows as a figure in the "
                       "house's window. Each room starts with its area's occupancy and presence "
                       "sensors (not camera motion, which flickers); add more or clear for none.",
      },
      "music": {
        "title": "Music per room",
        "description": "The players of each room. While one of them plays (or is paused), a note "
                       "shows on the room's page; tap it for title, volume, play/pause and skip. "
                       "Each room starts with all players of its area; take out the ones you "
                       "don't want (a TV, a camera speaker) or add others.",
      },
      "vacuum": {
        "title": "Vacuum robot",
        "description": "While the robot is out it drives along the floor it is on in the house "
                       "picture and shows in its room. Below: the area of each room on the "
                       "robot's map. Save once after changing the robot or its room sensor to "
                       "see its rooms here.",
        "data": {"vacuum": "Vacuum robot", "room_sensor": "Its current room (sensor)"},
      },
      "cars": {
        "title": "Cars and wallbox",
        "description": "Cars at home stand in the garage. When one is plugged in, a wallbox with a "
                       "cable shows next to it; it pulses while charging. The evcc vehicle tells "
                       "which car is on the wallbox.",
        "data": {"car_1": "Car 1 (home when this is home or on)", "car_1_evcc": "Car 1 in evcc",
                 "car_1_shape": "Car 1 looks", "car_2": "Car 2", "car_2_evcc": "Car 2 in evcc",
                 "car_2_shape": "Car 2 looks", "wallbox_connected": "Wallbox: car plugged in",
                 "wallbox_charging": "Wallbox: charging", "wallbox_vehicle": "Wallbox: which vehicle"},
      },
      "energy": {
        "title": "Solar and house battery",
        "description": "Five panels on the roof light up with the solar power, one per fifth of "
                       "the scale. The house battery stands left of the house: its fill is the "
                       "charge, an arrow shows charging (up) or discharging (down).",
        "data": {"pv": "Solar power", "pv_max": "Full scale (all panels lit)",
                 "battery": "House battery charge", "battery_power": "House battery power"},
        "data_description": {"battery_power": "Positive while discharging, as evcc reports it."},
      },
      "washer": {
        "title": "Washing machine",
        "description": "While it runs, a washing machine stands on the lawn by the shed with the "
                       "time left above it; when it is done its door blinks until it is emptied. "
                       "A bin going out takes its place.",
        "data": {"state": "Operation state", "remaining": "Time left"},
        "data_description": {"state": "run / pause / finished; without it, it runs while there is time left.",
                             "remaining": "A duration (h, min, s) or the time it ends."},
      },
      "display": {
        "title": "Display",
        "description": "Quiet hours: the display is off; a touch lights it for half a minute (that "
                       "first touch does nothing else), and so does the assistant. The display "
                       "dims with the room's light, down to a glow in the dark; the Display "
                       "brightness setting is how bright it gets in daylight. The light sensor "
                       "starts with the one in the board's own room (its area in Home Assistant).",
        "data": {"quiet_from": "Quiet hours from", "quiet_until": "Quiet hours until",
                 "lux": "Light sensor"},
        "data_description": {"quiet_from": "Leave both empty for no quiet hours.",
                             "lux": "Clear for a fixed brightness."},
      },
      "gestures": {
        "title": "Gestures",
        "description": "What the board does itself for each gesture. Every gesture also fires an event "
                       "and a device trigger in Home Assistant, whatever is chosen here.",
        "sections": sections,
      }}},
    "selector": {"action": {"options": ACTIONS},
                 "car_shape": {"options": {"sleek": "Sleek (like a Tesla)", "boxy": "Boxy (SUV)"}},
                 "pet": {"options": {"cat": "Cat", "dog": "Dog", "fish": "Fish in a bowl"}}},
    "entity": {
        "event": {"gesture": {"name": "Gesture",
                              "state_attributes": {"event_type": {"state": labels}}}},
        "number": {"display_brightness": {"name": "Display brightness"}, "volume": {"name": "Volume"}},
        "text": {"message": {"name": "Message"}},
        "button": {"show_message": {"name": "Show message"}},
    },
    "device_automation": {"trigger_type": labels},
}
out = os.path.join(ROOT, "custom_components", "mui_board")
for path in ("strings.json", "translations/en.json"):
    with open(os.path.join(out, path), "w") as f:
        json.dump(strings, f, indent=2, ensure_ascii=False)
        f.write("\n")
print("wrote strings.json and translations/en.json")
