"""Config flow: discovered over mDNS (_muiboard._tcp) or added by host.

Options: gesture actions, the house (areas per zone, weather), the lamps per room."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    AreaSelector,
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    AreaSelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TimeSelector,
)
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .client import async_fetch_hello
from .const import ACTIONS, DEFAULT_PORT, DOMAIN, GESTURES, MAX_FINGERS, fingers_of

_LOGGER = logging.getLogger(__name__)

PETS = ("cat", "dog", "fish")
CARS = 2  # cars that fit in the garage picture  # who sits on the garage roof (muiboard.scene.PETS)


class MuiBoardConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._host: str | None = None
        self._port = DEFAULT_PORT

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        mac = discovery_info.properties.get("mac")
        if not mac:
            return self.async_abort(reason="no_mac")
        await self.async_set_unique_id(format_mac(mac))
        self._host, self._port = discovery_info.host, discovery_info.port or DEFAULT_PORT
        self._abort_if_unique_id_configured(updates={CONF_HOST: self._host, CONF_PORT: self._port})
        self.context["title_placeholders"] = {"host": self._host}
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="mui Board", data={CONF_HOST: self._host, CONF_PORT: self._port})
        return self.async_show_form(step_id="confirm", description_placeholders={"host": self._host})

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host, port = user_input[CONF_HOST], user_input[CONF_PORT]
            try:
                hello = await async_fetch_hello(self.hass, host, port)
            except Exception as err:  # noqa: BLE001 - any failure means "can't reach it"
                _LOGGER.debug("mui Board %s:%s: %s", host, port, err)
                errors["base"] = "cannot_connect"
            else:
                mac = hello.get("device", {}).get("mac")
                if not mac:
                    return self.async_abort(reason="no_mac")
                await self.async_set_unique_id(format_mac(mac))
                self._abort_if_unique_id_configured(updates={CONF_HOST: host, CONF_PORT: port})
                return self.async_create_entry(title="mui Board", data={CONF_HOST: host, CONF_PORT: port})
        schema = vol.Schema({
            vol.Required(CONF_HOST, default=(user_input or {}).get(CONF_HOST, "mui-board.local")): str,
            vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return MuiBoardOptionsFlow()


class MuiBoardOptionsFlow(OptionsFlow):
    """Menu: gestures (a dropdown per gesture) or the house (which areas go where)."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["gestures", "house", "lights", "heaters", "thermometers", "humidity",
                                                       "presence", "music", "appliances", "vacuum", "cars", "energy",
                                                       "washer", "display"])

    async def async_step_house(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        from homeassistant.helpers import area_registry as ar

        from .home import default_trash, default_weather, effective_zones
        from .naming import ZONES

        if user_input is not None:
            zones = {z: user_input.get(z, []) for z in ZONES}
            # areas that exist now were seen: ones created later get added automatically
            known = [a.id for a in ar.async_get(self.hass).async_list_areas()]
            data = {**self.config_entry.options, "zones": zones, "zones_known": known,
                    "pet": user_input.get("pet", "cat"), "seasons": user_input.get("seasons", False),
                    "trash": user_input.get("trash") or ""}
            if user_input.get("weather"):
                data["weather"] = user_input["weather"]
            else:
                data.pop("weather", None)
            return self.async_create_entry(data=data)

        opts = self.config_entry.options
        zones = effective_zones(self.hass, opts)
        weather = opts.get("weather") or default_weather(self.hass)
        areas = AreaSelector(AreaSelectorConfig(multiple=True))
        fields: dict = {vol.Optional(z, default=zones.get(z, [])): areas for z in ZONES}
        key = vol.Optional("weather", default=weather) if weather else vol.Optional("weather")
        fields[key] = EntitySelector(EntitySelectorConfig(domain="weather"))
        trash = opts.get("trash", default_trash(self.hass))
        key = vol.Optional("trash", default=trash) if trash else vol.Optional("trash")
        fields[key] = EntitySelector(EntitySelectorConfig(domain="calendar"))
        fields[vol.Required("pet", default=opts.get("pet", "cat"))] = SelectSelector(SelectSelectorConfig(
            options=list(PETS), translation_key="pet", mode=SelectSelectorMode.LIST))
        fields[vol.Required("seasons", default=opts.get("seasons", False))] = BooleanSelector()
        return self.async_show_form(step_id="house", data_schema=vol.Schema(fields))

    async def async_step_lights(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """One lamp picker per room, keyed by the room's name; pre-filled with the area's lights.

        Only rooms whose choice differs from their area are stored, so lamps added to an area
        later still show up in the other rooms.
        """
        from .home import auto_lights

        rooms = self._rooms()
        current = self.config_entry.options.get("lights", {})

        if user_input is not None:
            lights = {}
            for name, area_id in rooms.items():
                chosen = list(user_input.get(name, []))
                if sorted(chosen) != sorted(auto_lights(self.hass, area_id)):
                    lights[area_id] = chosen
            return self.async_create_entry(data={**self.config_entry.options, "lights": lights})

        picker = EntitySelector(EntitySelectorConfig(domain=["light", "switch"], multiple=True))
        fields = {
            vol.Optional(name, default=current.get(area_id, auto_lights(self.hass, area_id))): picker
            for name, area_id in sorted(rooms.items())
        }
        return self.async_show_form(step_id="lights", data_schema=vol.Schema(fields))

    def _rooms(self) -> dict[str, str]:
        """Room name -> area id, for the rooms on the panel."""
        from homeassistant.helpers import area_registry as ar

        from .home import effective_zones

        areas = ar.async_get(self.hass)
        rooms = {}
        for ids in effective_zones(self.hass, self.config_entry.options).values():
            for area_id in ids:
                if (area := areas.async_get_area(area_id)) is not None:
                    rooms[area.name] = area_id
        return rooms

    async def _room_sensor_step(self, step_id: str, kind: str, selector: EntitySelector,
                                user_input: dict[str, Any] | None) -> ConfigFlowResult:
        """One field per room (keyed by its name), pre-filled with what the room uses now.

        Only choices that differ from the area's own are stored ("" / [] = none on purpose),
        so sensors added to an area later still count.
        """
        from .home import LIST_KINDS, auto_sensors

        rooms = self._rooms()
        sensors: dict[str, dict] = {k: dict(v) for k, v in self.config_entry.options.get("sensors", {}).items()}
        empty: Any = [] if kind in LIST_KINDS else ""

        def auto(area_id: str):
            chosen = sensors.get(area_id, {})
            heater = (chosen["heater"] or None) if "heater" in chosen and kind != "heater" else ...
            return auto_sensors(self.hass, area_id, heater)[kind]

        if user_input is not None:
            for name, area_id in rooms.items():
                value = user_input.get(name) or empty
                a = auto(area_id)
                same = sorted(value) == sorted(a) if kind in LIST_KINDS else value == a
                room = sensors.setdefault(area_id, {})
                if same:
                    room.pop(kind, None)
                else:
                    room[kind] = value
            sensors = {k: v for k, v in sensors.items() if v}
            return self.async_create_entry(data={**self.config_entry.options, "sensors": sensors})

        fields: dict = {}
        for name, area_id in sorted(rooms.items()):
            value = sensors.get(area_id, {}).get(kind, auto(area_id))
            fields[vol.Optional(name, default=value) if value else vol.Optional(name)] = selector
        return self.async_show_form(step_id=step_id, data_schema=vol.Schema(fields))

    async def async_step_heaters(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._room_sensor_step(
            "heaters", "heater", EntitySelector(EntitySelectorConfig(domain="climate")), user_input)

    async def async_step_thermometers(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        # a temperature sensor, or a thermostat (what it measures)
        return await self._room_sensor_step("thermometers", "temp", EntitySelector(EntitySelectorConfig(
            filter=[{"domain": "sensor", "device_class": "temperature"}, {"domain": "climate"}])),
            user_input)

    async def async_step_humidity(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._room_sensor_step("humidity", "humidity", EntitySelector(
            EntitySelectorConfig(domain="sensor", device_class="humidity")), user_input)

    async def async_step_presence(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._room_sensor_step("presence", "presence", EntitySelector(EntitySelectorConfig(
            domain="binary_sensor", device_class=["occupancy", "presence", "motion"], multiple=True)),
            user_input)

    async def async_step_music(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._room_sensor_step("music", "media", EntitySelector(EntitySelectorConfig(
            domain="media_player", multiple=True)), user_input)

    async def async_step_appliances(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._room_sensor_step("appliances", "appliance", EntitySelector(
            EntitySelectorConfig(domain=["switch", "input_boolean"])), user_input)

    async def async_step_vacuum(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The vacuum robot, its current-room sensor, and which area each of its rooms is.

        Robot rooms come from the sensor's list (its map); each one is pre-filled with the
        area of the same (or a similar) name on the map's floor.
        """
        from .home import build_vacuum, effective_zones, robot_room_names

        opts = self.config_entry.options
        vac = build_vacuum(self.hass, opts.get("vacuum"), effective_zones(self.hass, opts))
        names = robot_room_names(self.hass, vac.room_sensor) if vac else []

        if user_input is not None:
            data = {"entity": user_input.get("vacuum") or "",
                    "room_sensor": user_input.get("room_sensor") or "",
                    "rooms": {n: user_input.get(n) or "" for n in names}}
            return self.async_create_entry(data={**opts, "vacuum": data})

        def opt(key: str, value: str | None) -> vol.Optional:
            return vol.Optional(key, default=value) if value else vol.Optional(key)

        fields: dict = {
            opt("vacuum", vac.entity if vac else None): EntitySelector(EntitySelectorConfig(domain="vacuum")),
            opt("room_sensor", vac.room_sensor if vac else None): EntitySelector(EntitySelectorConfig(domain="sensor")),
        }
        for n in names:
            fields[opt(n, vac.area_of(self.hass, n))] = AreaSelector(AreaSelectorConfig())
        return self.async_show_form(step_id="vacuum", data_schema=vol.Schema(fields))

    async def async_step_cars(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Up to two cars (a tracker each, and which evcc vehicle it is) and the wallbox."""
        from .home import car_shape, default_garage

        opts = self.config_entry.options
        cur = {**default_garage(self.hass), **opts.get("cars", {})}
        cars = list(cur["cars"]) + [{}] * (CARS - len(cur["cars"]))

        if user_input is not None:
            new = []
            for i in range(1, CARS + 1):
                tracker = user_input.get(f"car_{i}") or ""
                if tracker:
                    new.append({"tracker": tracker, "evcc": user_input.get(f"car_{i}_evcc") or "",
                                "shape": user_input.get(f"car_{i}_shape") or car_shape(tracker)})
            data = {"cars": new, "connected": user_input.get("wallbox_connected") or "",
                    "charging": user_input.get("wallbox_charging") or "",
                    "vehicle": user_input.get("wallbox_vehicle") or ""}
            return self.async_create_entry(data={**opts, "cars": data})

        st = self.hass.states.get(cur["vehicle"]) if cur["vehicle"] else None
        vehicles = [v for v in ((st.attributes.get("options") or []) if st else []) if v != "null"]

        def opt(key: str, value: Any) -> vol.Optional:
            return vol.Optional(key, default=value) if value else vol.Optional(key)

        fields: dict = {}
        for i, c in enumerate(cars[:CARS], 1):
            fields[opt(f"car_{i}", c.get("tracker"))] = EntitySelector(
                EntitySelectorConfig(domain=["device_tracker", "person", "binary_sensor"]))
            fields[opt(f"car_{i}_evcc", c.get("evcc"))] = SelectSelector(SelectSelectorConfig(
                options=vehicles, custom_value=True, mode=SelectSelectorMode.DROPDOWN))
            fields[vol.Optional(f"car_{i}_shape", default=c.get("shape") or "boxy")] = SelectSelector(
                SelectSelectorConfig(options=["sleek", "boxy"], translation_key="car_shape",
                                     mode=SelectSelectorMode.LIST))
        fields[opt("wallbox_connected", cur["connected"])] = EntitySelector(EntitySelectorConfig(domain="binary_sensor"))
        fields[opt("wallbox_charging", cur["charging"])] = EntitySelector(EntitySelectorConfig(domain="binary_sensor"))
        fields[opt("wallbox_vehicle", cur["vehicle"])] = EntitySelector(EntitySelectorConfig(domain=["select", "sensor"]))
        return self.async_show_form(step_id="cars", data_schema=vol.Schema(fields))

    async def async_step_energy(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Solar power (and its full scale) and the house battery."""
        from .home import default_energy

        opts = self.config_entry.options
        cur = {**default_energy(self.hass), **opts.get("energy", {})}

        if user_input is not None:
            data = {k: user_input.get(k) or "" for k in ("pv", "battery", "battery_power")}
            data["pv_max"] = user_input.get("pv_max") or 15000
            return self.async_create_entry(data={**opts, "energy": data})

        def opt(key: str, value: Any) -> vol.Optional:
            return vol.Optional(key, default=value) if value else vol.Optional(key)

        power = EntitySelector(EntitySelectorConfig(domain="sensor", device_class="power"))
        fields = {
            opt("pv", cur["pv"]): power,
            vol.Required("pv_max", default=cur.get("pv_max") or 15000): NumberSelector(NumberSelectorConfig(
                min=1000, max=50000, step=500, unit_of_measurement="W", mode=NumberSelectorMode.BOX)),
            opt("battery", cur["battery"]): EntitySelector(EntitySelectorConfig(domain="sensor", device_class="battery")),
            opt("battery_power", cur["battery_power"]): power,
        }
        return self.async_show_form(step_id="energy", data_schema=vol.Schema(fields))

    async def async_step_washer(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The washing machine: its operation state and its time left (found by name)."""
        from .home import default_washer

        opts = self.config_entry.options
        cur = {**default_washer(self.hass), **opts.get("washer", {})}

        if user_input is not None:
            data = {k: user_input.get(k) or "" for k in ("state", "remaining")}
            return self.async_create_entry(data={**opts, "washer": data})

        def opt(key: str, value: Any) -> vol.Optional:
            return vol.Optional(key, default=value) if value else vol.Optional(key)

        fields = {
            opt("state", cur["state"]): EntitySelector(EntitySelectorConfig(domain=["sensor", "binary_sensor"])),
            opt("remaining", cur["remaining"]): EntitySelector(EntitySelectorConfig(domain="sensor")),
        }
        return self.async_show_form(step_id="washer", data_schema=vol.Schema(fields))

    async def async_step_display(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Quiet hours and the light sensor the display dims with (by default the one in the
        board's own room, its area; only another choice is stored)."""
        from .home import auto_lux, board_area, display_settings

        opts = self.config_entry.options
        cur = display_settings(self.hass, self.config_entry)

        if user_input is not None:
            area = board_area(self.hass, self.config_entry)
            data = {k: user_input.get(k) or "" for k in ("quiet_from", "quiet_until")}
            lux = user_input.get("lux") or ""
            if lux != (auto_lux(self.hass, area) or ""):
                data["lux"] = lux
            return self.async_create_entry(data={**opts, "display": data})

        def opt(key: str, value: Any) -> vol.Optional:
            return vol.Optional(key, default=value) if value else vol.Optional(key)

        fields = {
            opt("quiet_from", cur["quiet_from"]): TimeSelector(),
            opt("quiet_until", cur["quiet_until"]): TimeSelector(),
            opt("lux", cur["lux"]): EntitySelector(EntitySelectorConfig(domain="sensor", device_class="illuminance")),
        }
        return self.async_show_form(step_id="display", data_schema=vol.Schema(fields))

    async def async_step_gestures(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        from . import entry_actions

        if user_input is not None:
            actions: dict[str, str] = {}
            for group in user_input.values():
                actions.update(group)
            return self.async_create_entry(data={**self.config_entry.options, "actions": actions})

        current = entry_actions(self.config_entry)
        selector = SelectSelector(SelectSelectorConfig(
            options=ACTIONS, translation_key="action", mode=SelectSelectorMode.DROPDOWN))
        groups = {}
        for n in range(1, MAX_FINGERS + 1):
            fields = {vol.Required(g, default=current.get(g, "none")): selector
                      for g in GESTURES if fingers_of(g) == n}
            groups[vol.Required(f"fingers_{n}")] = section(vol.Schema(fields), {"collapsed": n > 1})
        return self.async_show_form(step_id="gestures", data_schema=vol.Schema(groups))
