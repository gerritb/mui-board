"""The house for the panel: zones and rooms from HA areas, their states, and room actions."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any

from homeassistant.components.cover import CoverEntityFeature
from homeassistant.const import ATTR_ENTITY_ID, STATE_ON, STATE_OPEN, STATE_OPENING
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import floor_registry as fr

from .naming import (ZONES, appliance_icon, guess_icon, guess_zone, lamp_label, match_robot_room, minutes_left, pick_washer,
                     short_label, trash_kinds, washer_phase)

_LOGGER = logging.getLogger(__name__)

ZONE_NAMES = {"og": "Obergeschoss", "eg": "Erdgeschoss", "wing": "Anbau", "garden": "Garten"}
# Shutters: moved with one tap on the panel.
SAFE_COVER_CLASSES = {None, "shutter", "blind", "shade", "curtain", "awning", "window"}
# Garage doors and gates: shown as a gate, moved only after a confirming second tap.
GATE_CLASSES = {"garage", "gate"}


@dataclass
class Room:
    area_id: str
    lights: list[str] = field(default_factory=list)
    covers: list[str] = field(default_factory=list)
    gates: list[str] = field(default_factory=list)
    temp: str | None = None
    climate: str | None = None
    presence: list[str] = field(default_factory=list)
    humidity: str | None = None
    media: list[str] = field(default_factory=list)
    appliance: str | None = None  # a switch shown in the room (a coffee machine ...)


@dataclass
class Vacuum:
    entity: str
    room_sensor: str | None = None  # the robot's own room name (from its map)
    map_select: str | None = None  # which map (floor) it is on
    rooms: dict[str, str] = field(default_factory=dict)  # robot room name -> area id (chosen)
    areas: list[tuple[str, str, str]] = field(default_factory=list)  # (id, name, zone) to match

    def area_of(self, hass: HomeAssistant, robot_room: str | None) -> str | None:
        if not robot_room:
            return None
        if robot_room in self.rooms:
            return self.rooms[robot_room] or None
        m = hass.states.get(self.map_select) if self.map_select else None
        hint = guess_zone("", m.state, None) if m else None
        return match_robot_room(robot_room, self.areas, hint)


@dataclass
class Garage:
    cars: list[dict] = field(default_factory=list)  # {"tracker", "evcc", "shape"}
    connected: str | None = None  # wallbox: a car is plugged in
    charging: str | None = None  # wallbox: it charges
    vehicle: str | None = None  # wallbox: which evcc vehicle is plugged in (select)

    @property
    def entity_ids(self) -> set[str]:
        ids = {c[k] for c in self.cars for k in ("tracker", "plug") if c.get(k)}
        return ids | {e for e in (self.connected, self.charging, self.vehicle) if e}


@dataclass
class Energy:
    pv: str | None = None  # W
    pv_max: float = 15000.0  # the top of the roof's scale
    battery: str | None = None  # %
    battery_power: str | None = None  # W, + = discharging (evcc)

    @property
    def entity_ids(self) -> set[str]:
        return {e for e in (self.pv, self.battery, self.battery_power) if e}


@dataclass
class Washer:
    state: str | None = None  # its operation state (run, pause, finished ...)
    remaining: str | None = None  # time left: a duration or the time it ends

    @property
    def entity_ids(self) -> set[str]:
        return {e for e in (self.state, self.remaining) if e}


@dataclass
class Display:
    lux: str | None = None  # the room's light sensor: the display dims with it
    quiet: tuple[str, str] | None = None  # (from, until): the display is off
    lamps: list[str] = field(default_factory=list)  # the board's room's lamps: on = keep it bright


@dataclass
class Home:
    model: dict  # sent to the board (see muiboard/ui.py)
    rooms: dict[str, Room]
    weather: str | None
    vacuum: Vacuum | None = None
    trash: str | None = None  # the waste collection calendar
    garage: Garage = field(default_factory=Garage)
    energy: Energy = field(default_factory=Energy)
    display: Display = field(default_factory=Display)
    washer: Washer = field(default_factory=Washer)

    @property
    def entity_ids(self) -> list[str]:
        ids = {"sun.sun"}
        if self.weather:
            ids.add(self.weather)
        for r in self.rooms.values():
            ids.update(r.lights)
            ids.update(r.covers)
            ids.update(r.gates)
            if r.temp:
                ids.add(r.temp)
            if r.climate:
                ids.add(r.climate)
            if r.humidity:
                ids.add(r.humidity)
            ids.update(r.presence)
            ids.update(r.media)
            if r.appliance:
                ids.add(r.appliance)
        if self.vacuum:
            ids.update(e for e in (self.vacuum.entity, self.vacuum.room_sensor, self.vacuum.map_select) if e)
        ids |= self.garage.entity_ids | self.energy.entity_ids | self.washer.entity_ids
        if self.display.lux:
            ids.add(self.display.lux)
        ids.update(self.display.lamps)
        return sorted(ids)


def default_zones(hass: HomeAssistant) -> dict[str, list[str]]:
    areas = ar.async_get(hass)
    floors = fr.async_get(hass)
    zones: dict[str, list[str]] = {z: [] for z in ZONES}
    for area in areas.async_list_areas():
        fl = floors.async_get_floor(area.floor_id) if area.floor_id else None
        z = guess_zone(area.name, fl.name if fl else None, fl.level if fl else None)
        if z:
            zones[z].append(area.id)
    return zones


def effective_zones(hass: HomeAssistant, opts: dict) -> dict[str, list[str]]:
    """The saved zones, plus areas created after they were saved (in their guessed zone)."""
    if not opts.get("zones"):
        return default_zones(hass)
    zones = {z: list(opts["zones"].get(z, [])) for z in ZONES}
    known = set(opts.get("zones_known", [])) | {a for ids in zones.values() for a in ids}
    for z, ids in default_zones(hass).items():
        zones[z] += [a for a in ids if a not in known]
    return zones


def default_vacuum(hass: HomeAssistant) -> str | None:
    ids = sorted(e.entity_id for e in er.async_get(hass).entities.values()
                 if e.domain == "vacuum" and not e.disabled_by)
    return ids[0] if ids else None


def vacuum_parts(hass: HomeAssistant, entity: str) -> tuple[str | None, str | None]:
    """(current room sensor, selected map select) on the robot's device, if it has them."""
    ents = er.async_get(hass)
    me = ents.async_get(entity)
    if me is None or me.device_id is None:
        return None, None
    room = mapsel = None
    for e in er.async_entries_for_device(ents, me.device_id):
        key = f"{e.translation_key or ''} {e.entity_id}"
        if e.domain == "sensor" and room is None and ("current_room" in key or "aktueller_raum" in key):
            room = e.entity_id
        elif e.domain == "select" and mapsel is None and ("selected_map" in key or "ausgewahlte_karte" in key):
            mapsel = e.entity_id
    return room, mapsel


def robot_room_names(hass: HomeAssistant, room_sensor: str | None) -> list[str]:
    st = hass.states.get(room_sensor) if room_sensor else None
    if st is None:
        return []
    names = list(st.attributes.get("options") or [])
    if st.state not in ("unknown", "unavailable", "") and st.state not in names:
        names.append(st.state)
    return names


def build_vacuum(hass: HomeAssistant, opts: dict | None, zones: dict[str, list[str]]) -> Vacuum | None:
    """opts: {"entity", "room_sensor", "rooms": {robot room: area id or ""}}; missing = guessed."""
    opts = opts or {}
    entity = opts.get("entity", default_vacuum(hass))
    if not entity:
        return None
    room_sensor, map_select = vacuum_parts(hass, entity)
    if "room_sensor" in opts:
        room_sensor = opts["room_sensor"] or None
    areas = ar.async_get(hass)
    known = [(a, area.name, z) for z, ids in zones.items() for a in ids
             if (area := areas.async_get_area(a)) is not None]
    return Vacuum(entity, room_sensor, map_select, dict(opts.get("rooms", {})), known)


def _ids(hass: HomeAssistant, domain: str) -> list[er.RegistryEntry]:
    return [e for e in er.async_get(hass).entities.values() if e.domain == domain and not e.disabled_by]


def car_shape(name: str) -> str:
    return "sleek" if any(k in name.lower() for k in ("tesla", "model", "taycan", "polestar")) else "boxy"


def default_garage(hass: HomeAssistant) -> dict:
    """Cars: trackers of devices that have an odometer. Wallbox: an evcc charge point
    (the one in the garage if there are several) and which evcc vehicle goes with which car."""
    ents = er.async_get(hass)
    cars = []
    for t in sorted(_ids(hass, "device_tracker"), key=lambda e: e.entity_id):
        if not t.device_id or "route" in t.entity_id:
            continue
        siblings = er.async_entries_for_device(ents, t.device_id)
        if not any(re.search(r"kilometerstand|odometer|mileage", e.entity_id) for e in siblings):
            continue
        if any(c["device"] == t.device_id for c in cars):
            continue
        dev = dr.async_get(hass).async_get(t.device_id)
        name = " ".join(filter(None, [dev.name_by_user, dev.name] if dev else [])) + " " + \
            " ".join(e.entity_id for e in siblings)
        plug = next((e.entity_id for e in siblings if e.domain == "binary_sensor"
                     and (e.device_class or e.original_device_class) == "plug"), "")
        cars.append({"device": t.device_id, "tracker": t.entity_id, "shape": car_shape(name),
                     "plug": plug, "_name": name})
    loadpoints = [e for e in _ids(hass, "binary_sensor")
                  if "evcc" in e.entity_id and re.search(r"_(verbunden|connected)$", e.entity_id)]
    loadpoints.sort(key=lambda e: ("garage" not in e.entity_id, e.entity_id))
    out: dict = {"cars": [], "connected": "", "charging": "", "vehicle": ""}
    vehicles: list[str] = []
    if loadpoints:
        prefix = re.sub(r"_(verbunden|connected)$", "", loadpoints[0].entity_id).split(".", 1)[1]
        out["connected"] = loadpoints[0].entity_id
        for suffix in ("ladt", "charging"):
            if ents.async_get(f"binary_sensor.{prefix}_{suffix}"):
                out["charging"] = f"binary_sensor.{prefix}_{suffix}"
        for suffix in ("fahrzeug", "vehicle"):
            if ents.async_get(f"select.{prefix}_{suffix}"):
                out["vehicle"] = f"select.{prefix}_{suffix}"
        st = hass.states.get(out["vehicle"]) if out["vehicle"] else None
        vehicles = [v for v in (st.attributes.get("options") or []) if v != "null"] if st else []
    for c in cars:
        match = next((v for v in vehicles if v.lower() in c["_name"].lower()), "")
        out["cars"].append({"tracker": c["tracker"], "evcc": match, "shape": c["shape"], "plug": c["plug"]})
    return out


def default_energy(hass: HomeAssistant) -> dict:
    """evcc's site sensors: PV power, house battery charge and power."""
    sensors = sorted(e.entity_id for e in _ids(hass, "sensor") if "evcc" in e.entity_id)

    def find(pattern: str) -> str:
        return next((e for e in sensors if re.search(pattern, e)), "")

    return {"pv": find(r"_(leistung_pv|pv_power)$"), "pv_max": 15000,
            "battery": find(r"_(batterie_ladezustand|battery_soc)$"),
            "battery_power": find(r"_(leistung_batterie|battery_power)$")}


def build_garage(hass: HomeAssistant, opts: dict | None) -> Garage:
    o = {**default_garage(hass), **(opts or {})}
    plugs = {c["tracker"]: c.get("plug", "") for c in default_garage(hass)["cars"]}
    cars = [{"tracker": c["tracker"], "evcc": c.get("evcc", ""),
             "shape": c.get("shape") or car_shape(c["tracker"]),
             "plug": c.get("plug") or plugs.get(c["tracker"], "")} for c in o["cars"] if c.get("tracker")]
    return Garage(cars, o["connected"] or None, o["charging"] or None, o["vehicle"] or None)


def build_energy(hass: HomeAssistant, opts: dict | None) -> Energy:
    o = {**default_energy(hass), **(opts or {})}
    return Energy(o["pv"] or None, float(o.get("pv_max") or 15000), o["battery"] or None,
                  o["battery_power"] or None)


def default_washer(hass: HomeAssistant) -> dict:
    """The washing machine's operation state and time left, guessed from the sensor ids."""
    return pick_washer([e.entity_id for e in _ids(hass, "sensor")])


def build_washer(hass: HomeAssistant, opts: dict | None) -> Washer:
    o = {**default_washer(hass), **(opts or {})}
    return Washer(o["state"] or None, o["remaining"] or None)


def default_trash(hass: HomeAssistant) -> str | None:
    """A waste collection calendar (Waste Collection Schedule or similar), if there is one."""
    ids = sorted(e.entity_id for e in er.async_get(hass).entities.values()
                 if e.domain == "calendar" and not e.disabled_by and
                 any(k in e.entity_id for k in ("waste", "abfall", "muell", "mull", "trash", "garbage")))
    return ids[0] if ids else None


def next_pickups(events: list[dict], today) -> dict[str, str]:
    """Calendar events -> the next pickup date (ISO) per bin, from today on."""
    nxt: dict[str, str] = {}
    for ev in events:
        day = str(ev.get("start", ""))[:10]
        if len(day) != 10 or day < today.isoformat():
            continue
        for kind in trash_kinds(ev.get("summary", "")):
            if kind not in nxt or day < nxt[kind]:
                nxt[kind] = day
    return nxt


def default_weather(hass: HomeAssistant) -> str | None:
    # From the registry, not the state machine: at HA startup we load before the weather
    # integration has written its first state.
    ids = sorted({e.entity_id for e in er.async_get(hass).entities.values()
                  if e.domain == "weather" and not e.disabled_by}
                 | set(hass.states.async_entity_ids("weather")))
    return "weather.home" if "weather.home" in ids else (ids[0] if ids else None)


def _area_entities(hass: HomeAssistant, area_id: str) -> list[er.RegistryEntry]:
    """Entities in an area: their own area, or their device's when they have none."""
    ents = er.async_get(hass)
    devs = dr.async_get(hass)
    out = [e for e in er.async_entries_for_area(ents, area_id)]
    for dev in dr.async_entries_for_area(devs, area_id):
        out += [e for e in er.async_entries_for_device(ents, dev.id) if e.area_id is None]
    return [e for e in out if not e.disabled_by and not e.hidden_by and e.entity_category is None]


def auto_lights(hass: HomeAssistant, area_id: str) -> list[str]:
    """The lights HA has in the area (what the panel switches unless the options say otherwise)."""
    return [e.entity_id for e in _area_entities(hass, area_id) if e.domain == "light"]


PRESENCE_CLASSES = {"occupancy", "presence"}  # not "motion": cameras flicker and see the cat


def auto_presence(hass: HomeAssistant, area_id: str) -> list[str]:
    return [e.entity_id for e in _area_entities(hass, area_id) if e.domain == "binary_sensor"
            and (e.device_class or e.original_device_class) in PRESENCE_CLASSES]


def board_area(hass: HomeAssistant, entry) -> str | None:
    """The area the board hangs in: its panel device's, else its voice satellite's (same MAC)."""
    from .const import DOMAIN

    devs = dr.async_get(hass)
    mac = entry.unique_id or ""
    ours = [d for d in _devices(devs) if (DOMAIN, mac) in d.identifiers]
    twins = [d for d in _devices(devs) if (dr.CONNECTION_NETWORK_MAC, mac) in d.connections]
    return next((d.area_id for d in ours + twins if d.area_id), None)


def _devices(devs) -> list:
    """All device entries (iterating the registry yields them in new HA, ids in older)."""
    out = []
    for d in list(devs.devices):
        out.append(d if hasattr(d, "identifiers") else devs.async_get(d))
    return [d for d in out if d is not None]


def auto_lux(hass: HomeAssistant, area_id: str | None) -> str | None:
    """The area's light sensor; one that sits in a presence sensor (made for rooms) first."""
    if not area_id:
        return None
    ents = _area_entities(hass, area_id)
    lux = [e for e in ents if e.domain == "sensor" and (e.device_class or e.original_device_class) == "illuminance"]
    presence_devs = {e.device_id for e in ents if e.entity_id in auto_presence(hass, area_id)}
    lux.sort(key=lambda e: e.device_id not in presence_devs)
    return lux[0].entity_id if lux else None


def display_settings(hass: HomeAssistant, entry) -> dict:
    """The display page's settings with the room's defaults filled in."""
    opts = entry.options.get("display", {})
    area = board_area(hass, entry)
    return {
        "quiet_from": opts.get("quiet_from") or "", "quiet_until": opts.get("quiet_until") or "",
        "lux": opts["lux"] if "lux" in opts else (auto_lux(hass, area) or ""),
    }


SENSOR_KINDS = ("heater", "temp", "humidity", "presence", "media")
LIST_KINDS = ("presence", "media")  # several entities per room


def auto_media(hass: HomeAssistant, area_id: str) -> list[str]:
    return [e.entity_id for e in _area_entities(hass, area_id) if e.domain == "media_player"]


def auto_sensors(hass: HomeAssistant, area_id: str, heater: str | None = ...) -> dict:
    """What a room uses unless the options say otherwise.

    heater: the first climate entity of the area (or `heater`, the one chosen in the options).
    temp: that thermostat (its measured temperature), else the area's temperature sensor,
          else the first temperature sensor. humidity: the area's humidity sensor or the
          first one. presence: occupancy / presence sensors.
    """
    ents = _area_entities(hass, area_id)
    area = ar.async_get(hass).async_get_area(area_id)

    def first(domain: str, cls: str | None = None) -> str | None:
        return next((e.entity_id for e in ents if e.domain == domain and
                     (cls is None or (e.device_class or e.original_device_class) == cls)), None)

    if heater is ...:
        heater = first("climate")
    temp = heater or getattr(area, "temperature_entity_id", None) or first("sensor", "temperature")
    humidity = getattr(area, "humidity_entity_id", None) or first("sensor", "humidity")
    appliance = next((e.entity_id for e in ents if e.domain == "switch" and
                      appliance_icon(f"{e.entity_id} {e.name or e.original_name or ''}")), None)
    return {"heater": heater or "", "temp": temp or "", "humidity": humidity or "",
            "presence": auto_presence(hass, area_id), "media": auto_media(hass, area_id),
            "appliance": appliance or ""}


def room_sensors(hass: HomeAssistant, area_id: str, chosen: dict) -> dict:
    """The sensors a room uses: the options' choices over the area's own."""
    heater = (chosen["heater"] or None) if "heater" in chosen else ...
    return {**auto_sensors(hass, area_id, heater), **chosen}


def lamp_model(hass: HomeAssistant, eid: str, area_name: str) -> dict:
    """{"id", "name" (without the room), "dim" (has a brightness)} for the lamp page."""
    st = hass.states.get(eid)
    entry = er.async_get(hass).async_get(eid)
    name = (st.attributes.get("friendly_name") if st else None) or \
        (entry and (entry.name or entry.original_name)) or eid.split(".", 1)[1].replace("_", " ")
    modes = (st.attributes.get("supported_color_modes") or []) if st else []
    dim = eid.startswith("light.") and any(m != "onoff" for m in modes)
    return {"id": eid, "name": lamp_label(str(name), area_name), "dim": dim}


def _lamp_state(hass: HomeAssistant, eid: str) -> dict:
    st = hass.states.get(eid)
    if st is None or st.state in ("unavailable", "unknown"):
        return {"on": None, "b": None}
    b = st.attributes.get("brightness")
    on = st.state == STATE_ON
    return {"on": on, "b": round(b * 100 / 255) if on and isinstance(b, (int, float)) else None}


HOT_C = 40  # a heater that can go above this (sauna) needs a confirming tap to switch on


def climate_model(hass: HomeAssistant, eid: str) -> dict:
    """What the board needs to draw the heater menu."""
    st = hass.states.get(eid)
    a = st.attributes if st else {}
    hvac = a.get("hvac_modes") or ["off", "auto", "heat"]
    modes = [m for m in ("off", "auto", "heat") if m in hvac]
    if "boost" in (a.get("preset_modes") or []):
        modes.append("boost")
    step = a.get("target_temp_step") or 0.5
    hi = a.get("max_temp", 30)
    return {"modes": modes, "step": step, "min": a.get("min_temp", 5), "max": hi,
            "confirm": hi > HOT_C}


def _appliance_icon(hass: HomeAssistant, eid: str) -> str:
    st = hass.states.get(eid)
    name = (st.attributes.get("friendly_name") if st else None) or ""
    return appliance_icon(f"{eid} {name}") or "plug"


def build_home(hass: HomeAssistant, zones: dict[str, list[str]], weather: str | None,
               lights: dict[str, list[str]] | None = None,
               sensors: dict[str, dict] | None = None, look: dict | None = None,
               vacuum: dict | None = None) -> Home:
    """lights: area_id -> chosen lamps (light or switch entities), replacing the area's own.
    sensors: area_id -> {"temp": sensor|"", "heater": climate|"", "presence": [binary_sensor]}
    ("" / [] = none), replacing the area's own. look: {"pet", "seasons"}."""
    lights = lights or {}
    sensors = sensors or {}
    areas = ar.async_get(hass)
    rooms: dict[str, Room] = {}
    model_zones = []
    for zid in ZONES:
        zone_rooms = []
        for area_id in zones.get(zid, []):
            area = areas.async_get_area(area_id)
            if area is None:
                continue
            room = Room(area_id)
            for e in _area_entities(hass, area_id):
                dom = e.entity_id.split(".", 1)[0]
                cls = e.device_class or e.original_device_class
                if dom == "light":
                    room.lights.append(e.entity_id)
                elif dom == "cover" and cls in SAFE_COVER_CLASSES:
                    room.covers.append(e.entity_id)
                elif dom == "cover" and cls in GATE_CLASSES:
                    room.gates.append(e.entity_id)
            if area_id in lights:
                room.lights = list(lights[area_id])
            rs = room_sensors(hass, area_id, sensors.get(area_id, {}))
            room.climate = rs["heater"] or None
            room.temp = rs["temp"] or None
            room.humidity = rs["humidity"] or None
            room.presence = list(rs["presence"])
            room.media = list(rs["media"])
            room.appliance = rs.get("appliance") or None
            rooms[area_id] = room
            zone_rooms.append({
                "id": area_id,
                "label": area.name,
                "short": short_label(area.name),
                "icon": guess_icon(area.name, area.icon),
                "light": bool(room.lights),
                "lamps": [lamp_model(hass, e, area.name) for e in room.lights],
                "cover": bool(room.covers),
                "gate": bool(room.gates),
                "climate": climate_model(hass, room.climate) if room.climate else None,
                "presence": bool(room.presence),
                "appliance": {"icon": _appliance_icon(hass, room.appliance)} if room.appliance else None,
            })
        model_zones.append({"id": zid, "name": ZONE_NAMES[zid], "rooms": zone_rooms})
    look = look or {}
    vac = build_vacuum(hass, vacuum, zones)
    model = {"pet": look.get("pet", "cat"), "seasons": bool(look.get("seasons")), "lang": hass.config.language,
             "vacuum": vac is not None, "zones": model_zones}
    garage = build_garage(hass, (look or {}).get("cars"))
    model["cars"] = [{"id": c["tracker"], "shape": c["shape"]} for c in garage.cars]
    home = Home(model, rooms, weather, vac)
    home.garage = garage
    home.energy = build_energy(hass, (look or {}).get("energy"))
    home.washer = build_washer(hass, (look or {}).get("washer"))
    return home


TRASH_DAYS = 40  # look this far ahead for each bin's next pickup


def _float(state) -> float | None:
    try:
        return float(state.state)
    except (AttributeError, TypeError, ValueError):
        return None


def _temperature(hass: HomeAssistant, eid: str) -> float | None:
    """A temperature sensor's value, or what a thermostat measures."""
    st = hass.states.get(eid)
    if st is not None and eid.startswith("climate."):
        try:
            return float(st.attributes.get("current_temperature"))
        except (TypeError, ValueError):
            return None
    return _float(st)


def _cover_position(hass: HomeAssistant, covers: list[str]) -> int | None:
    pos = []
    for eid in covers:
        st = hass.states.get(eid)
        if st is None or st.state in ("unknown", "unavailable"):
            continue
        p = st.attributes.get("current_position")
        pos.append(int(p) if p is not None else (100 if st.state in (STATE_OPEN, STATE_OPENING) else 0))
    return round(sum(pos) / len(pos)) if pos else None


def _gate_state(hass: HomeAssistant, gates: list[str]) -> str | None:
    states = [s.state for e in gates if (s := hass.states.get(e)) is not None]
    for st in ("opening", "closing", "open"):
        if st in states:
            return st
    return "closed" if "closed" in states else None


def _climate_state(hass: HomeAssistant, eid: str) -> dict | None:
    st = hass.states.get(eid)
    if st is None or st.state in ("unknown", "unavailable"):
        return None
    a = st.attributes
    return {"mode": "boost" if a.get("preset_mode") == "boost" else st.state,
            "target": a.get("temperature"), "current": a.get("current_temperature"),
            "heating": a.get("hvac_action") == "heating"}


def active_player(hass: HomeAssistant, players: list[str]):
    """The room's player that plays, else one that is paused (its state), else None."""
    states = [s for e in players if (s := hass.states.get(e)) is not None]
    for want in ("playing", "paused"):
        for st in states:
            if st.state == want:
                return st
    return None


def _media_state(hass: HomeAssistant, players: list[str]) -> dict | None:
    st = active_player(hass, players)
    if st is None:
        return None
    a = st.attributes
    artist = a.get("media_artist") or a.get("media_album_name") or a.get("media_channel") or a.get("app_name")
    return {"state": st.state, "title": a.get("media_title") or a.get("friendly_name"),
            "artist": artist, "volume": a.get("volume_level")}


def _present(hass: HomeAssistant, sensors: list[str]) -> bool | None:
    states = [s.state for e in sensors if (s := hass.states.get(e)) is not None
              and s.state in (STATE_ON, "off")]
    return (STATE_ON in states) if states else None


def _on(hass: HomeAssistant, eid: str | None) -> bool:
    return bool(eid) and (s := hass.states.get(eid)) is not None and s.state == STATE_ON


def _garage_states(hass: HomeAssistant, g: Garage) -> dict:
    cars = {}
    for c in g.cars:
        st = hass.states.get(c["tracker"])
        cars[c["tracker"]] = bool(st and st.state == "home")
    state = "charging" if _on(hass, g.charging) else "plugged" if _on(hass, g.connected) else None
    v = hass.states.get(g.vehicle) if g.vehicle else None
    car = next((c["tracker"] for c in g.cars if v and c.get("evcc") and c["evcc"] == v.state), None)
    if car is None:  # evcc's name didn't match: the car that says it is plugged in
        car = next((c["tracker"] for c in g.cars if _on(hass, c.get("plug"))), None)
    return {"cars": cars, "wallbox": {"state": state, "car": car}}


def _energy_state(hass: HomeAssistant, e: Energy) -> dict:
    def val(eid):
        return _float(hass.states.get(eid)) if eid else None

    return {"pv": val(e.pv), "pv_max": e.pv_max, "battery": val(e.battery),
            "battery_power": val(e.battery_power)}


def _washer_state(hass: HomeAssistant, w: Washer) -> dict | None:
    if not (w.state or w.remaining):
        return None
    st = hass.states.get(w.state) if w.state else None
    rem = hass.states.get(w.remaining) if w.remaining else None
    left = minutes_left(rem.state, rem.attributes.get("unit_of_measurement"),
                        rem.attributes.get("device_class"), None) if rem else None
    phase = washer_phase(st.state if st else None, left)
    return {"state": phase, "left": left if phase in ("run", "pause") else None} if phase else None


def _on(hass: HomeAssistant, eid: str) -> bool | None:
    st = hass.states.get(eid)
    return None if st is None or st.state in ("unknown", "unavailable") else st.state == STATE_ON


def _vacuum_state(hass: HomeAssistant, vac: Vacuum) -> dict | None:
    st = hass.states.get(vac.entity)
    if st is None or st.state in ("unknown", "unavailable"):
        return None
    room = hass.states.get(vac.room_sensor) if vac.room_sensor else None
    return {"state": st.state, "room": vac.area_of(hass, room.state if room else None)}


def forecast_days(raw: list[dict]) -> list[dict]:
    """HA daily forecast -> 5 cells for the board."""
    from homeassistant.util import dt as dt_util

    out = []
    for f in raw[:5]:
        when = dt_util.parse_datetime(str(f.get("datetime", "")))
        out.append({"wd": dt_util.as_local(when).weekday() if when else None,
                    "condition": f.get("condition"), "hi": f.get("temperature"),
                    "lo": f.get("templow")})
    return out


async def solar_today(hass: HomeAssistant, eid: str) -> dict:
    """{"hours": mean W per hour of today, "today_kwh"} from the PV power sensor's 5-minute
    statistics (it needs a state class, as evcc's has); {} when there are none."""
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import statistics_during_period
    from homeassistant.util import dt as dt_util

    from .energy import hourly

    try:
        rows = await get_instance(hass).async_add_executor_job(
            statistics_during_period, hass, dt_util.start_of_local_day(), None, {eid}, "5minute",
            None, {"mean"})
    except Exception:  # noqa: BLE001 - no recorder, no statistics: just no bars
        _LOGGER.warning("no statistics for %s", eid, exc_info=True)
        return {}
    st = hass.states.get(eid)
    unit = (st.attributes.get("unit_of_measurement") if st else None) or "W"
    hours, kwh = hourly(rows.get(eid, []), dt_util.get_default_time_zone(),
                        1000.0 if unit.lower() == "kw" else 1.0)
    return {"hours": hours, "today_kwh": kwh}


def collect_states(hass: HomeAssistant, home: Home, forecast: list | None = None,
                   trash: dict | None = None, solar: dict | None = None) -> dict[str, Any]:
    rooms = {}
    for area_id, r in home.rooms.items():
        lights = [hass.states.get(e) for e in r.lights]
        rooms[area_id] = {
            "light": any(s is not None and s.state == STATE_ON for s in lights) if r.lights else None,
            "lamps": {e: _lamp_state(hass, e) for e in r.lights},
            "cover": _cover_position(hass, r.covers) if r.covers else None,
            "gate": _gate_state(hass, r.gates) if r.gates else None,
            "temp": _temperature(hass, r.temp) if r.temp else None,
            "humidity": _float(hass.states.get(r.humidity)) if r.humidity else None,
            "climate": _climate_state(hass, r.climate) if r.climate else None,
            "present": _present(hass, r.presence) if r.presence else None,
            "media": _media_state(hass, r.media) if r.media else None,
            "appliance": _on(hass, r.appliance) if r.appliance else None,
        }
    w = hass.states.get(home.weather) if home.weather else None
    sun = hass.states.get("sun.sun")
    return {
        "rooms": rooms,
        "weather": {"condition": w.state if w else None,
                    "temp": w.attributes.get("temperature") if w else None},
        "night": bool(sun and sun.state == "below_horizon"),
        "forecast": forecast or [],
        "vacuum": _vacuum_state(hass, home.vacuum) if home.vacuum else None,
        "trash": trash or {},
        **_garage_states(hass, home.garage),
        "energy": {**_energy_state(hass, home.energy), **(solar or {})},
        "washer": _washer_state(hass, home.washer),
        "display": {"quiet": list(home.display.quiet) if home.display.quiet else None,
                    "lux": _float(hass.states.get(home.display.lux)) if home.display.lux else None,
                    "lit": any(_on(hass, e) for e in home.display.lamps)},
    }


async def room_action(hass: HomeAssistant, home: Home, area_id: str, what: str, value: Any = None) -> None:
    room = home.rooms.get(area_id)
    if room is None:
        _LOGGER.warning("room_action for unknown room %s", area_id)
        return
    if what == "light_toggle" and room.lights:
        any_on = any((s := hass.states.get(e)) is not None and s.state == STATE_ON for e in room.lights)
        # homeassistant.turn_on/off: the chosen lamps may also be switches (smart plugs)
        await hass.services.async_call("homeassistant", "turn_off" if any_on else "turn_on",
                                       {ATTR_ENTITY_ID: room.lights}, blocking=False)
    elif what == "appliance_toggle" and room.appliance:
        await hass.services.async_call("homeassistant", "toggle", {ATTR_ENTITY_ID: room.appliance},
                                       blocking=False)
    elif what == "lamp_toggle" and value in room.lights:
        await hass.services.async_call("homeassistant", "toggle", {ATTR_ENTITY_ID: value}, blocking=False)
    elif what == "lamp_brightness" and isinstance(value, dict) and value.get("id") in room.lights:
        eid, pct = value["id"], max(0, min(100, int(value.get("b") or 0)))
        if pct == 0:
            await hass.services.async_call("light", "turn_off", {ATTR_ENTITY_ID: eid}, blocking=False)
        else:
            await hass.services.async_call("light", "turn_on", {ATTR_ENTITY_ID: eid, "brightness_pct": pct},
                                           blocking=False)
    elif what == "cover_set" and room.covers and value is not None:
        pos = max(0, min(100, int(value)))
        for eid in room.covers:
            st = hass.states.get(eid)
            feats = st.attributes.get("supported_features", 0) if st else 0
            if feats & CoverEntityFeature.SET_POSITION:
                await hass.services.async_call("cover", "set_cover_position",
                                               {ATTR_ENTITY_ID: eid, "position": pos}, blocking=False)
            else:
                await hass.services.async_call("cover", "open_cover" if pos >= 50 else "close_cover",
                                               {ATTR_ENTITY_ID: eid}, blocking=False)
    elif what == "climate_target" and room.climate and value is not None:
        await hass.services.async_call("climate", "set_temperature",
                                       {ATTR_ENTITY_ID: room.climate, "temperature": float(value)},
                                       blocking=False)
    elif what == "climate_mode" and room.climate and value in ("off", "auto", "heat", "boost"):
        st = hass.states.get(room.climate)
        presets = (st.attributes.get("preset_modes") or []) if st else []
        target = {ATTR_ENTITY_ID: room.climate}
        if value == "boost":
            await hass.services.async_call("climate", "set_preset_mode",
                                           {**target, "preset_mode": "boost"}, blocking=True)
            return
        if st and st.attributes.get("preset_mode") == "boost" and "none" in presets:
            await hass.services.async_call("climate", "set_preset_mode",
                                           {**target, "preset_mode": "none"}, blocking=True)
        await hass.services.async_call("climate", "set_hvac_mode", {**target, "hvac_mode": value},
                                       blocking=False)
    elif what in ("media", "media_volume") and room.media:
        st = active_player(hass, room.media)
        if st is None:
            return
        target = {ATTR_ENTITY_ID: st.entity_id}
        if what == "media_volume" and value is not None:
            await hass.services.async_call("media_player", "volume_set",
                                           {**target, "volume_level": max(0.0, min(1.0, float(value)))},
                                           blocking=False)
            return
        service = {"play_pause": "media_play_pause", "next": "media_next_track",
                   "previous": "media_previous_track"}.get(value)
        if service:
            await hass.services.async_call("media_player", service, target, blocking=False)
    elif what == "gate_toggle" and room.gates:
        # the panel already asked for a confirming second tap
        state = _gate_state(hass, room.gates)
        service = "close_cover" if state in ("open", "opening") else "open_cover"
        _LOGGER.info("mui Board: %s %s", service, ", ".join(room.gates))
        await hass.services.async_call("cover", service, {ATTR_ENTITY_ID: room.gates}, blocking=False)
    else:
        _LOGGER.warning("room_action %s not possible in %s", what, area_id)


class HomeSync:
    """Keeps the board's house in step with HA: rooms on (re)connect, states on every change."""

    DEBOUNCE_S = 0.3
    FORECAST_S = 1800  # forecast refresh
    SOLAR_S = 300  # today's solar bars (the recorder's 5-minute statistics)

    def __init__(self, hass: HomeAssistant, entry, client) -> None:
        self.hass = hass
        self.entry = entry
        self.client = client
        self.home: Home | None = None
        self._unsub_states = None
        self._unsub_later = None
        self._unsub_forecast = None
        self._unsub_solar = None
        self.forecast: list[dict] = []
        self.solar: dict = {}
        self.trash: dict[str, str] = {}

    def rebuild(self) -> None:
        from homeassistant.helpers.event import async_track_state_change_event

        from homeassistant.helpers.event import async_track_time_interval
        from datetime import timedelta

        opts = self.entry.options
        weather = opts.get("weather") or default_weather(self.hass)
        self.home = build_home(self.hass, effective_zones(self.hass, opts), weather,
                               opts.get("lights"), opts.get("sensors"),
                               {"pet": opts.get("pet", "cat"), "seasons": opts.get("seasons", False),
                                "cars": opts.get("cars"), "energy": opts.get("energy"),
                                "washer": opts.get("washer")},
                               opts.get("vacuum"))
        self.home.trash = opts.get("trash", default_trash(self.hass)) or None
        disp = display_settings(self.hass, self.entry)
        area = board_area(self.hass, self.entry)
        room = self.home.rooms.get(area) if area else None
        lamps = list(room.lights) if room else (
            [e.entity_id for e in _area_entities(self.hass, area) if e.domain == "light"] if area else [])
        self.home.display = Display(disp["lux"] or None, (disp["quiet_from"], disp["quiet_until"])
                                    if disp["quiet_from"] and disp["quiet_until"] else None, lamps)
        if self._unsub_forecast is None:
            self._unsub_forecast = async_track_time_interval(
                self.hass, self._forecast_tick, timedelta(seconds=self.FORECAST_S))
        if self._unsub_solar is None:
            self._unsub_solar = async_track_time_interval(
                self.hass, self._solar_tick, timedelta(seconds=self.SOLAR_S))
        if self._unsub_states:
            self._unsub_states()
        self._unsub_states = async_track_state_change_event(self.hass, self.home.entity_ids, self._changed)

    async def push_all(self) -> None:
        if self.home is None:
            self.rebuild()
        if not self.client.connected:
            return  # sent on connect
        await self.client.send({"type": "set_home", "home": self.home.model})
        await self.refresh_forecast()
        await self.refresh_trash()
        await self.refresh_solar()
        await self.push_states()

    async def refresh_solar(self) -> None:
        pv = self.home.energy.pv if self.home else None
        self.solar = await solar_today(self.hass, pv) if pv else {}

    async def _solar_tick(self, _now) -> None:
        await self.refresh_solar()
        await self.push_states()

    async def refresh_trash(self) -> None:
        from datetime import timedelta

        from homeassistant.util import dt as dt_util

        cal = self.home.trash if self.home else None
        if not cal or self.hass.states.get(cal) is None:
            self.trash = {}
            return
        start = dt_util.start_of_local_day()
        try:
            resp = await self.hass.services.async_call(
                "calendar", "get_events",
                {ATTR_ENTITY_ID: cal, "start_date_time": start.isoformat(),
                 "end_date_time": (start + timedelta(days=TRASH_DAYS)).isoformat()},
                blocking=True, return_response=True)
        except Exception as err:  # noqa: BLE001 - no bins is fine
            _LOGGER.debug("waste calendar %s: %s", cal, err)
            return
        self.trash = next_pickups((resp or {}).get(cal, {}).get("events", []), start.date())

    async def refresh_forecast(self) -> None:
        w = self.home.weather if self.home else None
        if not w or self.hass.states.get(w) is None:
            return
        try:
            resp = await self.hass.services.async_call(
                "weather", "get_forecasts", {ATTR_ENTITY_ID: w, "type": "daily"},
                blocking=True, return_response=True)
        except Exception as err:  # noqa: BLE001 - no forecast is fine, the house still works
            _LOGGER.debug("forecast for %s: %s", w, err)
            return
        self.forecast = forecast_days((resp or {}).get(w, {}).get("forecast", []))

    async def _forecast_tick(self, _now) -> None:
        await self.refresh_forecast()
        await self.refresh_trash()
        await self.push_states()

    async def push_states(self) -> None:
        if self.home is not None and self.client.connected:
            await self.client.send({"type": "states",
                                    "states": collect_states(self.hass, self.home, self.forecast,
                                                             self.trash, self.solar)})

    def _changed(self, _event) -> None:
        from homeassistant.helpers.event import async_call_later

        if self._unsub_later is None:
            self._unsub_later = async_call_later(self.hass, self.DEBOUNCE_S, self._flush)

    async def _flush(self, _now) -> None:
        self._unsub_later = None
        await self.push_states()

    async def on_room_action(self, msg: dict) -> None:
        if self.home is not None:
            await room_action(self.hass, self.home, msg.get("room", ""), msg.get("what", ""),
                              msg.get("value"))

    def stop(self) -> None:
        if self._unsub_forecast:
            self._unsub_forecast()
        if self._unsub_solar:
            self._unsub_solar()
        if self._unsub_states:
            self._unsub_states()
        if self._unsub_later:
            self._unsub_later()
