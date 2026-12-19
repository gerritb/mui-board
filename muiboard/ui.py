"""Panel navigation: house -> zone (floor / wing / garden) -> room, and what each tap means.

Pure (no display, no network): muiboard.service feeds gestures and HA data, renders
ui.frame() and sends ui's requests to Home Assistant.

Home model (from the HA integration):
  {"pet": "cat"|"dog"|"fish", "seasons": bool, "lang": HA's language ("de", "en", ...),
   "zones": [{"id": "og"|"eg"|"wing"|"garden", "name": str,
              "rooms": [{"id": area_id, "label": str, "short": str, "icon": str,
                         "light": bool, "cover": bool, "gate": bool, "presence": bool,
                         "lamps": [{"id": entity_id, "name": str, "dim": bool}],
                         "climate": None | {"modes": [...], "step", "min", "max",
                                            "confirm": bool (hot things like a sauna)}}]}]}
States: {"rooms": {area_id: {"light": bool|None, "cover": int|None (position, 100 = open),
                             "lamps": {entity_id: {"on": bool|None, "b": 0..100|None}},
                             "gate": "open"|"closed"|"opening"|"closing"|None,
                             "temp": float|None, "humidity": float|None, "present": bool|None,
                             "media": {"state": "playing"|"paused", "title", "artist",
                                       "volume": 0..1|None}|None,
                             "climate": {"mode", "target", "current", "heating"}|None}},
         "weather": {"condition": str|None, "temp": float|None}, "night": bool,
         "forecast": [{"wd": 0..6 (Monday = 0), "condition": str, "hi": float, "lo": float}, ...],
         "vacuum": {"state": "cleaning"|"returning"|"paused"|"idle"|"error"|"docked",
                    "room": area_id|None} | None,
         "trash": {"rest"|"gelb"|"papier"|"bio": "YYYY-MM-DD" (next pickup)},
         "cars": {car_id: at home}, "wallbox": {"state": None|"plugged"|"charging", "car": id|None},
         "energy": {"pv": W, "pv_max": W, "battery": % | None, "battery_power": W (+ = discharging),
                    "hours": [mean PV W per hour of today, 0..23, None = no data], "today_kwh": kWh}}
Home model also: "cars": [{"id", "shape": "sleek"|"boxy"}], in garage order.
"""

from __future__ import annotations

import datetime
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from . import i18n, scene
from .gestures import Gesture

IDLE_BACK_S = 30.0  # back to the house after this long without touch
BAR_BACK_S = 4.0  # shutter bar -> room after this long without touch
FULLY_OPEN = 98  # a shutter at or above this is open: a tap closes it
ASK_S = 5.0  # the garage gate needs a second tap within this time
PENDING_S = 90.0  # forget optimistic states HA never confirmed
SEND_HEAT_S = 1.5  # +/- taps are collected this long before the thermostat hears about it
WEATHER_BACK_S = 15.0  # forecast -> house
ROBOT_OUT = ("cleaning", "returning", "paused", "idle", "error")  # shown; docked: hidden
WIGGLE_S = 1.5  # one way of the robot's little wiggle on the lawn
ROOM_LAP_S = 12.0  # one way across the room screen's floor


def back_and_forth(now: float, lap: float) -> tuple[float, bool]:
    """(position 0..1, heading right) for something driving to and fro, one way per lap."""
    t = (now / lap) % 2
    return (t, True) if t <= 1 else (2 - t, False)
BATTERY_IDLE_W = 50  # below this the house battery counts as resting
TRASH_UNTIL_H = 12  # a bin shows from the day before a pickup until this hour on the day


def easter(year: int) -> datetime.date:
    """Easter Sunday (Gregorian, anonymous algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return datetime.date(year, month, day + 1)


def pet_today(pet: str, seasons: bool, today: datetime.date) -> str:
    """The pet, or with seasons on: bunny Good Friday..Easter Monday, pumpkin Oct 24-31,
    Santa Dec 23-26."""
    if seasons:
        e = easter(today.year)
        if e - datetime.timedelta(days=2) <= today <= e + datetime.timedelta(days=1):
            return "bunny"
        if today.month == 10 and 24 <= today.day <= 31:
            return "pumpkin"
        if today.month == 12 and 23 <= today.day <= 26:
            return "santa"
    return pet if pet in scene.PETS else "cat"
ZONE_KIND = {"og": "roof", "eg": "floor", "wing": "floor", "garden": "outdoor"}


@dataclass
class Ui:
    home: dict = field(default_factory=lambda: {"zones": []})
    states: dict = field(default_factory=dict)
    screen: str = "house"  # "house", "zone", "room", "bar", "heat", "media", "lamps", "dim", "weather", "bins", "battery", "solar"
    zone: Optional[str] = None
    room: Optional[str] = None
    lamp: Optional[str] = None  # the lamp on the dimmer screen
    lamp_page: int = 0
    last_touch: float = 0.0
    pending: dict = field(default_factory=dict)  # room -> optimistic {"light", "cover", "at"} until HA confirms
    ask: Optional[tuple] = None  # (room, prompt, until): waits for a confirming tap
    outbox: Optional[tuple] = None  # (due, request): the target temperature, sent when taps stop
    clock: Callable[[], datetime.datetime] = field(default=datetime.datetime.now)  # wall clock

    # ----------------------------------------------------------- data

    def set_home(self, home: dict) -> None:
        self.home = home or {"zones": []}
        i18n.set_lang(self.home.get("lang"))
        if self.zone and not self._zone(self.zone):
            self.go_home()
        elif self.room and not self._room(self.room):
            self.screen, self.room = "zone", None

    def set_states(self, states: dict) -> None:
        self.states = states or {}
        for rid, p in list(self.pending.items()):  # HA reported back: the real state wins
            st = self._room_state(rid)
            if "light" in p and st.get("light") == p["light"]:
                del p["light"]
            if "appliance" in p and st.get("appliance") == p["appliance"]:
                del p["appliance"]
            if "cover" in p and st.get("cover") is not None and abs(st["cover"] - p["cover"]) <= 5:
                del p["cover"]
            for eid, want in list(p.get("lamps", {}).items()):
                have = (st.get("lamps") or {}).get(eid) or {}
                if have.get("on") == want["on"] and (
                        want.get("b") is None or abs((have.get("b") or 0) - want["b"]) <= 5):
                    del p["lamps"][eid]
            if p.get("lamps") == {}:
                del p["lamps"]
            if "media" in p and st.get("media"):
                m, want = st["media"], p["media"]
                if all(m.get(k) == v or (k == "volume" and m.get(k) is not None
                                         and abs(m[k] - v) < 0.02) for k, v in want.items()):
                    del p["media"]
            if "climate" in p and st.get("climate"):
                c, want = st["climate"], p["climate"]
                if all(c.get(k) == v for k, v in want.items()):
                    del p["climate"]
            if set(p) <= {"at"}:
                del self.pending[rid]

    def _zone(self, zid: str) -> Optional[dict]:
        return next((z for z in self.home.get("zones", []) if z["id"] == zid), None)

    def _room(self, rid: str) -> Optional[dict]:
        z = self._zone(self.zone) if self.zone else None
        return next((r for r in (z or {}).get("rooms", []) if r["id"] == rid), None)

    def _room_state(self, rid: str) -> dict:
        return self.states.get("rooms", {}).get(rid, {})

    def light_on(self, rid: str) -> Optional[bool]:
        if "light" in self.pending.get(rid, {}):
            return self.pending[rid]["light"]
        return self._room_state(rid).get("light")

    def appliance_on(self, rid: str) -> Optional[bool]:
        if "appliance" in self.pending.get(rid, {}):
            return self.pending[rid]["appliance"]
        return self._room_state(rid).get("appliance")

    def lamps(self, rid: str) -> list[dict]:
        """The room's lamps with their state: [{"id", "name", "dim", "on", "b"}]."""
        r = self._room(rid) or {}
        have = self._room_state(rid).get("lamps") or {}
        want = self.pending.get(rid, {}).get("lamps", {})
        return [{**l, **(have.get(l["id"]) or {"on": None, "b": None}), **want.get(l["id"], {})}
                for l in r.get("lamps") or []]

    def _lamp_pages(self, rid: str) -> list[list[dict]]:
        ls, per = self.lamps(rid), scene.LAMPS_PER_PAGE
        if len(ls) <= per:
            return [ls]
        return [ls[i:i + per - 1] for i in range(0, len(ls), per - 1)]

    def _pend_lamp(self, rid: str, eid: str, want: dict, now: float) -> None:
        lamps = dict(self.pending.get(rid, {}).get("lamps", {}))
        lamps[eid] = want
        self._pend(rid, "lamps", lamps, now)

    def cover_pos(self, rid: str) -> Optional[int]:
        if "cover" in self.pending.get(rid, {}):
            return self.pending[rid]["cover"]
        return self._room_state(rid).get("cover")

    def media(self, rid: str) -> Optional[dict]:
        m = self._room_state(rid).get("media")
        if not m or m.get("state") not in ("playing", "paused"):
            return None
        return {**m, **self.pending.get(rid, {}).get("media", {})}

    def climate(self, rid: str) -> Optional[dict]:
        c = self._room_state(rid).get("climate")
        if c is None:
            return None
        return {**c, **self.pending.get(rid, {}).get("climate", {})}

    def _pend(self, rid: str, key: str, value, now: float) -> None:
        self.pending.setdefault(rid, {})[key] = value
        self.pending[rid]["at"] = now

    # ----------------------------------------------------------- navigation

    def go_home(self) -> None:
        self.screen, self.zone, self.room, self.ask = "house", None, None, None

    def tick(self, now: float) -> list[dict]:
        """Timeouts; returns requests that are due (the collected target temperature)."""
        out = []
        if self.outbox and now >= self.outbox[0]:
            out.append(self.outbox[1])
            self.outbox = None
        if self.ask and now > self.ask[2]:
            self.ask = None
        for rid in [r for r, p in self.pending.items() if now - p.get("at", now) > PENDING_S]:
            del self.pending[rid]
        if self.screen == "bar" and now - self.last_touch > BAR_BACK_S:
            self.screen = "room"
        if self.screen == "dim" and now - self.last_touch > BAR_BACK_S:
            self.screen = "lamps"
        if self.screen in ("weather", "bins", "battery", "solar") and now - self.last_touch > WEATHER_BACK_S:
            self.go_home()
        if self.screen != "house" and now - self.last_touch > IDLE_BACK_S:
            self.go_home()
        return out

    def _flush(self) -> list[dict]:
        if self.outbox is None:
            return []
        req, self.outbox = self.outbox[1], None
        return [req]

    def gesture(self, g: Gesture, gid: str, now: Optional[float] = None) -> tuple[bool, list[dict]]:
        """Handle a gesture. Returns (consumed, requests for HA).

        Consumed gestures don't run their configured local action (a tap on the house opens a
        floor instead of starting the assistant). Swipes left/right and multi-finger gestures
        are never consumed.
        """
        now = time.monotonic() if now is None else now
        self.last_touch = now
        if self.screen == "house":
            if gid == "tap":  # every tap on the house is ours; other gestures run their action
                x0, y0, x1, y1 = scene.TRASH_BOX
                if self.trash_due() and x0 <= g.x <= x1 and y0 <= g.y <= y1:
                    self.screen = "bins"
                    return True, []
                x0, y0, x1, y1 = scene.SOLAR_BOX
                if self.energy()[0] is not None and x0 <= g.x <= x1 and y0 <= g.y <= y1:
                    self.screen = "solar"
                    return True, []
                x0, y0, x1, y1 = scene.BATTERY_BOX
                if self.energy()[1] is not None and x0 <= g.x <= x1 and y0 <= g.y <= y1:
                    self.screen = "battery"
                    return True, []
                zid = scene.house_hit(g.x, g.y)
                if zid == "cat":  # the pet is the assistant button
                    return True, [{"type": "local", "action": "assist"}]
                if zid == "sky":
                    self.screen = "weather"
                elif self._zone(zid) and self._zone(zid)["rooms"]:
                    self.screen, self.zone = "zone", zid
                return True, []
            return False, []
        if self.screen in ("weather", "bins", "battery", "solar"):
            if gid in ("tap", "swipe_down", "swipe_up"):
                self.go_home()
                return True, []
            return False, []
        if gid == "swipe_down":
            out = self._flush()
            self.go_home()
            return True, out
        if gid == "swipe_up":
            self.ask = None
            if self.screen == "dim":
                self.screen = "lamps"
                return True, []
            if self.screen in ("bar", "heat", "media", "lamps"):
                out = self._flush()
                self.screen = "room"
                return True, out
            if self.screen == "room":
                self.screen, self.room = "zone", None
            else:
                self.go_home()
            return True, []
        if self.screen == "zone" and gid == "tap":
            rooms = self._zone(self.zone)["rooms"]
            i = scene.floor_hit(g.x, len(rooms))
            if i is not None:
                self.screen, self.room = "room", rooms[i]["id"]
            return True, []
        if self.screen == "room" and gid in ("tap", "long_press"):
            return self._room_touch(g, gid == "long_press", now)
        if self.screen == "lamps" and gid in ("tap", "long_press"):
            return True, self._lamps_touch(g, gid == "long_press", now)
        if self.screen == "dim" and gid == "tap" and self.lamp:
            pct = scene.bar_hit(g.x)  # 0 (left end) = off
            self._pend_lamp(self.room, self.lamp, {"on": pct > 0, "b": pct or None}, now)
            return True, [{"type": "room_action", "room": self.room, "what": "lamp_brightness",
                           "value": {"id": self.lamp, "b": pct}}]
        if self.screen == "heat" and gid == "tap":
            return True, self._heat_tap(g, now)
        if self.screen == "media" and gid == "tap":
            return True, self._media_tap(g, now)
        if self.screen == "bar" and gid == "tap":
            closed = scene.bar_hit(g.x)
            self._pend(self.room, "cover", 100 - closed, now)
            return True, [{"type": "room_action", "room": self.room, "what": "cover_set",
                           "value": 100 - closed}]
        return False, []

    def _room_touch(self, g: Gesture, long: bool, now: float) -> tuple[bool, list[dict]]:
        """Tap: the quick thing (light on/off, music play/pause, shutter open/close).
        Long press: the details (shutter bar, media controls). A long press beside them
        keeps its configured action (stop)."""
        r = self._room(self.room)
        if r is None:
            return not long, []
        rid, what = r["id"], scene.room_hit(g.x, g.y, bool(r.get("appliance")))
        x0, y0, x1, y1 = scene.ROOM_MUSIC_BOX
        if self.media(rid) and x0 <= g.x <= x1 and y0 <= g.y <= y1:
            if long:
                self.screen = "media"
                return True, []
            return True, self._media_press(rid, "play_pause", now)
        if what == "appliance":  # tap or long press: on/off (nothing more to show)
            self._pend(rid, "appliance", not bool(self.appliance_on(rid)), now)
            return True, [{"type": "room_action", "room": rid, "what": "appliance_toggle"}]
        if what == "light" and r.get("light"):
            if long and r.get("lamps"):
                self.screen, self.lamp_page = "lamps", 0
                return True, []
            self._pend(rid, "light", not bool(self.light_on(rid)), now)
            return True, [{"type": "room_action", "room": rid, "what": "light_toggle"}]
        if what == "cover" and r.get("gate"):
            return True, self._gate_tap(r, now)
        if what == "cover" and r.get("cover"):
            if long:
                self.screen = "bar"
                return True, []
            pos = self.cover_pos(rid)
            target = 0 if pos is not None and pos >= FULLY_OPEN else 100  # not quite open: open
            self._pend(rid, "cover", target, now)
            return True, [{"type": "room_action", "room": rid, "what": "cover_set", "value": target}]
        if what == "heat" and r.get("climate") and self.climate(rid):
            self.screen, self.ask = "heat", None
            return True, []
        return not long, []

    def _lamps_touch(self, g: Gesture, long: bool, now: float) -> list[dict]:
        """Tap: that lamp on/off. Long press on a dimmable one: its dimmer."""
        pages = self._lamp_pages(self.room)
        self.lamp_page %= len(pages)
        i = scene.lamp_hit(g.x, g.y)
        if len(pages) > 1 and i == scene.LAMPS_PER_PAGE - 1:
            self.lamp_page = (self.lamp_page + 1) % len(pages)
            return []
        page = pages[self.lamp_page]
        if i >= len(page):
            return []
        lamp = page[i]
        if long and lamp.get("dim"):
            self.screen, self.lamp = "dim", lamp["id"]
            return []
        self._pend_lamp(self.room, lamp["id"], {"on": not lamp.get("on")}, now)
        return [{"type": "room_action", "room": self.room, "what": "lamp_toggle", "value": lamp["id"]}]

    def _heat_tap(self, g: Gesture, now: float) -> list[dict]:
        r = self._room(self.room) or {}
        cfg, c = r.get("climate") or {}, self.climate(self.room) or {}
        modes = cfg.get("modes", [])
        hit = scene.heat_hit(g.x, g.y, len(modes))
        if hit is None:
            return []
        kind, i = hit
        if kind == "mode":
            mode = modes[i]
            if mode == c.get("mode"):
                return []
            # hot things (sauna) need a second tap to switch on
            if cfg.get("confirm") and c.get("mode") == "off" and mode != "off":
                if not (self.ask and self.ask[0] == self.room and self.ask[1] == mode
                        and now <= self.ask[2]):
                    self.ask = (self.room, mode, now + ASK_S)
                    return []
            self.ask = None
            self._pend(self.room, "climate", {"mode": mode}, now)
            return self._flush() + [{"type": "room_action", "room": self.room, "what": "climate_mode",
                                     "value": mode}]
        if c.get("mode") == "off" or c.get("target") is None:
            return []
        step = cfg.get("step") or 0.5
        t = c["target"] + (step if kind == "plus" else -step)
        t = max(cfg.get("min", 5), min(cfg.get("max", 30), round(t / step) * step))
        self._pend(self.room, "climate", {**self.pending.get(self.room, {}).get("climate", {}),
                                          "target": t}, now)
        self.outbox = (now + SEND_HEAT_S, {"type": "room_action", "room": self.room,
                                           "what": "climate_target", "value": t})
        return []

    VOLUME_STEP = 0.05

    def _media_tap(self, g: Gesture, now: float) -> list[dict]:
        m = self.media(self.room)
        button = scene.media_hit(g.x, g.y)
        if m is None or button is None:
            return []
        return self._media_press(self.room, button, now)

    def _media_press(self, rid: str, button: str, now: float) -> list[dict]:
        m = self.media(rid)
        want = dict(self.pending.get(rid, {}).get("media", {}))
        if button == "play_pause":
            want["state"] = "paused" if m["state"] == "playing" else "playing"
        elif button in ("volume_up", "volume_down") and m.get("volume") is not None:
            step = self.VOLUME_STEP if button == "volume_up" else -self.VOLUME_STEP
            want["volume"] = round(max(0.0, min(1.0, m["volume"] + step)), 2)
            self._pend(rid, "media", want, now)
            return [{"type": "room_action", "room": rid, "what": "media_volume",
                     "value": want["volume"]}]
        if want:
            self._pend(rid, "media", want, now)
        return [{"type": "room_action", "room": rid, "what": "media", "value": button}]

    def gate_state(self, rid: str) -> Optional[str]:
        return self._room_state(rid).get("gate")

    def _gate_tap(self, r: dict, now: float) -> list[dict]:
        """First tap asks ("OPEN?" / "CLOSE?"), a second tap within ASK_S moves the real door."""
        if self.ask and self.ask[0] == r["id"] and now <= self.ask[2]:
            self.ask = None
            return [{"type": "room_action", "room": r["id"], "what": "gate_toggle"}]
        prompt = i18n.t("close?") if self.gate_state(r["id"]) in ("open", "opening") else i18n.t("open?")
        self.ask = (r["id"], prompt, now + ASK_S)
        return []

    # ----------------------------------------------------------- drawing

    def bin_rows(self) -> dict[str, tuple[str, bool]]:
        """kind -> (when, goes out now): "TODAY", "TOMORROW" or "WE 16"."""
        now = self.clock()
        rows = {}
        for kind, iso in (self.states.get("trash") or {}).items():
            try:
                day = datetime.date.fromisoformat(iso)
            except (TypeError, ValueError):
                continue
            days = (day - now.date()).days
            if days < 0:
                continue
            when = (i18n.t("today") if days == 0 else i18n.t("tomorrow") if days == 1
                    else f"{i18n.weekday(day.weekday())} {day.day}")
            rows[kind] = (when, days == 1 or (days == 0 and now.hour < TRASH_UNTIL_H))
        return rows

    def trash_due(self) -> bool:
        return any(due for _, due in self.bin_rows().values())

    def garage(self) -> tuple[list[str], Optional[str]]:
        """(shapes of the cars at home, the one on the wallbox first; wallbox state)."""
        home = (self.states.get("cars") or {})
        cars = [c for c in self.home.get("cars", []) if home.get(c["id"])]
        wb = self.states.get("wallbox") or {}
        state = wb.get("state") if cars else None
        if state:
            on_wb = next((c for c in cars if c["id"] == wb.get("car")), cars[0])
            cars = [on_wb] + [c for c in cars if c is not on_wb]
        return [c.get("shape", "sleek") for c in cars], state

    def washer(self) -> Optional[tuple]:
        """(state "run" / "pause" / "done", minutes left or None) for the house picture, else None."""
        w = self.states.get("washer") or {}
        if w.get("state") not in ("run", "pause", "done"):
            return None
        left = w.get("left")
        return w["state"], None if left is None else max(0, int(left))

    def garage_door(self) -> Optional[str]:
        """The garage door on the house picture: open/closed/opening/closing, None if unknown."""
        for z in self.home.get("zones", []):
            for r in z["rooms"]:
                if z["id"] == "wing" and r.get("gate"):
                    st = self.gate_state(r["id"])
                    return st if st in ("open", "closed", "opening", "closing") else None
        return None

    def energy(self) -> tuple[Optional[float], Optional[tuple]]:
        """(solar 0..1 of its scale or None, (battery 0..1, flow) or None)."""
        e = self.states.get("energy") or {}
        solar = None
        if e.get("pv") is not None:
            solar = round(max(0.0, e["pv"]) / (e.get("pv_max") or 15000), 1)  # the panels' steps
        battery = None
        if e.get("battery") is not None:
            p = e.get("battery_power") or 0
            flow = "discharging" if p > BATTERY_IDLE_W else "charging" if p < -BATTERY_IDLE_W else None
            battery = (round(e["battery"] / 100, 1), flow)
        return solar, battery

    def _robot_in(self, rid: str) -> Optional[str]:
        state, room = self.robot()
        return state if room == rid else None

    def present(self, rid: str) -> bool:
        return bool(self._room_state(rid).get("present"))

    def _house_people(self) -> set:
        """Where to draw someone: hallways in the door, the sauna, else the zone's window."""
        people = set()
        for z in self.home.get("zones", []):
            for r in z["rooms"]:
                if not self.present(r["id"]):
                    continue
                icon = r.get("icon")
                if z["id"] == "garden":
                    if icon == "steam":
                        people.add("sauna")
                elif icon in ("door", "stairs"):
                    people.add("door")
                elif not (z["id"] == "wing" and icon == "car"):
                    people.add(z["id"])
        return people

    def robot(self) -> tuple[Optional[str], Optional[str]]:
        """(state, room) while the robot is out, else (None, None)."""
        v = self.states.get("vacuum") or {}
        if v.get("state") not in ROBOT_OUT:
            return None, None
        return v["state"], v.get("room")

    def _house_robot(self, now: float) -> Optional[tuple]:
        """(wiggle phase, error, heading right) while the robot is out, else None."""
        state, _ = self.robot()
        if state is None:
            return None
        phase, right = back_and_forth(now, WIGGLE_S) if self._driving(state) else (0.5, False)
        return phase, state == "error", right

    @staticmethod
    def _driving(state: str) -> bool:
        return state in ("cleaning", "returning")

    def _room_robot(self, rid: str, now: float) -> Optional[tuple]:
        state = self._robot_in(rid)
        if state is None:
            return None
        phase, right = back_and_forth(now, ROOM_LAP_S) if self._driving(state) else (0.5, False)
        return state, phase, right

    def _house_lit(self) -> set:
        lit = set()
        for z in self.home.get("zones", []):
            for r in z["rooms"]:
                if not self.light_on(r["id"]):
                    continue
                if z["id"] == "wing" and r.get("icon") == "car":
                    lit.add("garage")
                elif z["id"] == "garden":
                    if r.get("icon") == "steam":
                        lit.add("sauna")
                else:
                    lit.add(z["id"])
        return lit

    def frame(self, frame: int, clock: str, today: Optional[datetime.date] = None,
              now: Optional[float] = None):
        w = self.states.get("weather", {})
        weather = scene.weather_kind(w.get("condition"))
        if self.screen == "bins":
            return scene.bins(self.bin_rows(), frame)
        if self.screen == "solar":
            e = self.states.get("energy") or {}
            return scene.solar_page(e.get("pv"), e.get("hours"), e.get("today_kwh"),
                                    self.clock().hour, frame)
        if self.screen == "battery":
            e = self.states.get("energy") or {}
            return scene.battery_page(e.get("battery"), e.get("battery_power"), BATTERY_IDLE_W, frame)
        if self.screen == "weather":
            days = [{"day": i18n.weekday(f["wd"]) if isinstance(f.get("wd"), int) else f.get("day", ""), "kind": scene.weather_kind(f.get("condition")),
                     "hi": f.get("hi"), "lo": f.get("lo")} for f in self.states.get("forecast") or []]
            return scene.forecast(days, frame)
        if self.screen == "media" and self.room:
            m = self.media(self.room)
            if m is None:  # stopped meanwhile
                self.screen = "room"
            else:
                return scene.media(m.get("title") or "", m.get("artist") or "",
                                   m.get("state") == "playing", m.get("volume"), frame)
        if self.screen == "heat" and self.room:
            r = self._room(self.room) or {}
            cfg, c = r.get("climate") or {}, self.climate(self.room) or {}
            ask = self.ask[1] if self.ask and self.ask[0] == self.room else None
            return scene.heat(r.get("label", ""), c.get("mode"), c.get("target"), c.get("current"),
                              bool(c.get("heating")), cfg.get("modes", []), cfg.get("step") or 0.5,
                              ask, frame)
        if self.screen == "lamps" and self.room:
            pages = self._lamp_pages(self.room)
            self.lamp_page %= len(pages)
            more = f"{self.lamp_page + 1}/{len(pages)}" if len(pages) > 1 else None
            return scene.lamps([(l["name"], l.get("on"), l.get("dim")) for l in pages[self.lamp_page]], more)
        if self.screen == "dim" and self.room:
            lamp = next((l for l in self.lamps(self.room) if l["id"] == self.lamp), None)
            if lamp is None:
                self.screen = "lamps"
            else:
                return scene.dim_bar(lamp["name"], lamp.get("b"), lamp.get("on"))
        if self.screen == "bar" and self.room:
            r = self._room(self.room) or {}
            pos = self.cover_pos(self.room)
            return scene.cover_bar(r.get("label", ""), None if pos is None else 100 - int(pos), frame)
        if self.screen == "room" and self.room:
            r = self._room(self.room) or {}
            st = self._room_state(self.room)
            pos = self.cover_pos(self.room)
            side = "gate" if r.get("gate") else "window" if r.get("cover") else None
            ask = self.ask[1] if self.ask and self.ask[0] == self.room else None
            c = self.climate(self.room) if r.get("climate") else None
            temp = st.get("temp") if st.get("temp") is not None else (c or {}).get("current")
            return scene.room(
                r.get("label", ""), r.get("icon", "door"),
                self.light_on(self.room) if r.get("light") else None,
                None if pos is None else 100 - int(pos),
                temp, weather, frame, side=side, gate=st.get("gate"), ask=ask,
                heat=(c.get("mode"), c.get("target"), bool(c.get("heating"))) if c else None,
                someone=self.present(self.room), humidity=st.get("humidity"),
                vacuum=self._room_robot(self.room, time.monotonic() if now is None else now),
                music=(self.media(self.room) or {}).get("state"),
                appliance=((r["appliance"].get("icon", "plug"), self.appliance_on(self.room))
                           if r.get("appliance") else None))
        if self.screen == "zone" and self.zone:
            z = self._zone(self.zone) or {"rooms": []}
            rooms = [(r.get("short") or r.get("label", ""), r.get("icon", "door"),
                      self.light_on(r["id"]) if r.get("light") else None, self.present(r["id"]),
                      self._room_robot(r["id"], time.monotonic() if now is None else now))
                     for r in z["rooms"]]
            return scene.floor(rooms, ZONE_KIND.get(self.zone, "floor"))
        t = w.get("temp")
        pet = pet_today(self.home.get("pet", "cat"), bool(self.home.get("seasons")),
                        today or self.clock().date())
        return scene.house(weather, bool(self.states.get("night")), self._house_lit(), frame,
                           None if t is None else f"{round(t)}°", clock, pet, self._house_people(),
                           self._house_robot(time.monotonic() if now is None else now),
                           self.trash_due(), *self.garage(), *self.energy(), self.garage_door(),
                           self.washer())
