#!/usr/bin/env python3
# run with the project venv: .venv/bin/python scripts/render_screens.py
"""Render the panel's screens for the README (docs/screens/*.png) from a made-up house.

The pictures go through muiboard.ui like on the Board; each pixel is drawn as a warm LED dot.
"""
import datetime
import os
import sys

from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from muiboard import scene  # noqa: E402
from muiboard.ui import Ui  # noqa: E402

OUT = os.path.join(ROOT, "docs", "screens")
SCALE, DOT = 5, 4  # px per LED, dot size
LED, OFF, BG = (255, 214, 160), (34, 27, 22), (20, 16, 13)

HEAT = {"modes": ["off", "auto", "heat", "boost"], "step": 0.5, "min": 5, "max": 30}
LAMPS = [{"id": f"light.{n.lower().replace(' ', '_')}", "name": n, "dim": d} for n, d in (
    ("Ceiling", True), ("Pendant", True), ("Counter", True), ("Cabinet", False), ("Window", True),
    ("Stove", True), ("Shelf", False))]
HOME = {"lang": "en", "pet": "cat", "seasons": False, "vacuum": True, "cars": [{"id": "car1", "shape": "sleek"}],
        "zones": [
            {"id": "og", "name": "Upstairs", "rooms": [
                {"id": "bed", "label": "Bedroom", "short": "Bed", "icon": "bed", "light": True,
                 "cover": True, "presence": True, "climate": HEAT},
                {"id": "kids", "label": "Kids", "short": "Kids", "icon": "heart", "light": True,
                 "cover": True, "presence": True},
                {"id": "bath", "label": "Bathroom", "short": "Bath", "icon": "tub", "light": True},
            ]},
            {"id": "eg", "name": "Downstairs", "rooms": [
                {"id": "kitchen", "label": "Kitchen", "short": "Kitchen", "icon": "pot", "light": True,
                 "cover": True, "presence": True, "climate": HEAT, "lamps": LAMPS},
                {"id": "living", "label": "Living room", "short": "Living", "icon": "sofa", "light": True,
                 "cover": True, "presence": True},
                {"id": "hall", "label": "Hall", "short": "Hall", "icon": "door", "light": True, "presence": True},
            ]},
            {"id": "wing", "name": "Wing", "rooms": [
                {"id": "office", "label": "Office", "short": "Office", "icon": "desk", "light": True, "cover": True},
                {"id": "garage", "label": "Garage", "short": "Garage", "icon": "car", "light": True, "gate": True},
            ]},
            {"id": "garden", "name": "Garden", "rooms": [
                {"id": "garden", "label": "Garden", "short": "Garden", "icon": "tree", "light": True},
            ]},
        ]}
ROOMS = {
    "bed": {"light": False, "cover": 20, "temp": 19.0, "present": False,
            "climate": {"mode": "auto", "target": 19.0, "current": 19.0, "heating": False}},
    "kids": {"light": True, "cover": 100, "temp": 20.5, "present": True},
    "bath": {"light": False, "temp": 22.0},
    "kitchen": {"light": True, "cover": 70, "temp": 21.5, "humidity": 48, "present": True,
                "climate": {"mode": "heat", "target": 21.5, "current": 20.8, "heating": True},
                "media": {"state": "playing", "title": "Morning Jazz", "artist": "Radio", "volume": 0.35},
                "lamps": {l["id"]: {"on": i in (0, 2, 5), "b": 60 if i in (0, 2, 5) else None}
                          for i, l in enumerate(LAMPS)}},
    "living": {"light": False, "cover": 100, "temp": 21.0, "present": False},
    "hall": {"light": True, "present": False},
    "office": {"light": True, "cover": 100, "temp": 20.0},
    "garage": {"light": False, "gate": "closed"},
    "garden": {"light": False},
}
STATES = {
    "rooms": ROOMS, "weather": {"condition": "partlycloudy", "temp": 14.0}, "night": False,
    "forecast": [{"wd": d, "condition": c, "hi": h, "lo": l} for d, c, h, l in (
        (0, "sunny", 18, 7), (1, "partlycloudy", 16, 8), (2, "rainy", 12, 6),
        (3, "cloudy", 13, 5), (4, "sunny", 17, 6))],
    "vacuum": {"state": "cleaning", "room": "kitchen"},
    "trash": {"rest": "2026-05-05", "gelb": "2026-05-12", "papier": "2026-05-19", "bio": "2026-05-05"},
    "cars": {"car1": True}, "wallbox": {"state": "charging", "car": "car1"},
    "energy": {"pv": 6200, "pv_max": 10000, "battery": 64, "battery_power": -1500, "today_kwh": 41.3,
               "hours": [None] * 6 + [100, 600, 1900, 3400, 4800, 5900, 6600, 6800, 6500, 5600, 4300, 2700,
                                      1100, 200] + [None] * 4},
}
TODAY = datetime.datetime(2026, 5, 4, 18, 30)  # the evening before a pickup


def leds(img: Image.Image) -> Image.Image:
    out = Image.new("RGB", (img.width * SCALE, img.height * SCALE), BG)
    d = ImageDraw.Draw(out)
    px = img.load()
    for y in range(img.height):
        for x in range(img.width):
            x0, y0 = x * SCALE, y * SCALE
            d.rounded_rectangle([x0, y0, x0 + DOT - 1, y0 + DOT - 1], radius=1, fill=LED if px[x, y] else OFF)
    return out


def ui(**states) -> Ui:
    u = Ui(clock=lambda: TODAY)
    u.set_home(HOME)
    u.set_states({**STATES, **states})
    return u


def shot(name: str, u: Ui, frame: int = 0, clock: str = "18:30", now: float = 3.0) -> None:
    leds(u.frame(frame, clock, today=TODAY.date(), now=now)).save(os.path.join(OUT, name + ".png"))


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    shot("house", ui())
    night = {"night": True, "weather": {"condition": "clear-night", "temp": 8.0}, "vacuum": None,
             "energy": {"pv": 0, "pv_max": 10000, "battery": 40, "battery_power": 400}}
    shot("house-night", ui(**night), clock="22:15")
    u = ui()
    u.screen, u.zone = "zone", "eg"
    shot("floor", u)
    u.screen, u.room = "room", "kitchen"
    shot("room", u)
    u.screen = "lamps"
    shot("lamps", u)
    u.screen, u.lamp = "dim", "light.ceiling"
    shot("dimmer", u)
    u.screen = "heat"
    shot("heat", u)
    u.screen = "media"
    shot("media", u)
    u.screen, u.zone, u.room = "bar", "og", "bed"
    shot("shutter", u)
    u = ui()
    u.screen = "weather"
    shot("forecast", u)
    u.screen = "bins"
    shot("bins", u)
    u.screen = "battery"
    shot("battery", u)
    u.screen = "solar"
    shot("solar", u)
    leds(scene.message("Dinner is ready! Come down, there are pancakes.")).save(os.path.join(OUT, "message.png"))
    print("wrote", ", ".join(sorted(os.listdir(OUT))))


if __name__ == "__main__":
    main()
