"""mui Board: gestures on the wood as HA events/triggers, local gesture actions, display."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.start import async_at_started

from .client import MuiBoardClient
from .const import DEFAULT_ACTIONS, DOMAIN, EVENT_GESTURE
from .home import HomeSync

PLATFORMS = [Platform.BUTTON, Platform.EVENT, Platform.NUMBER, Platform.TEXT]

type MuiBoardConfigEntry = ConfigEntry[MuiBoardClient]


def entry_actions(entry: ConfigEntry) -> dict[str, str]:
    """Gesture -> action from the options, defaults until the user configured them."""
    actions = entry.options.get("actions")
    return dict(DEFAULT_ACTIONS) if actions is None else {g: a for g, a in actions.items() if a != "none"}


def _device_fields(entry: ConfigEntry) -> dict:
    mac = entry.unique_id or ""
    return {
        "identifiers": {(DOMAIN, mac)},
        # A device belongs to one integration, so this is a device of its own next to the
        # voice satellite's "mui Board" (ESPHome); the shared Wi-Fi MAC links them.
        "connections": {(dr.CONNECTION_NETWORK_MAC, mac)},
        "name": "mui Board Panel",
        "manufacturer": "mui Lab",
        "model": "mui Board Gen 2 (touch, display)",
    }


def device_info(entry: ConfigEntry) -> dr.DeviceInfo:
    return dr.DeviceInfo(**_device_fields(entry))


async def async_setup_entry(hass: HomeAssistant, entry: MuiBoardConfigEntry) -> bool:
    client = MuiBoardClient(hass, entry.data[CONF_HOST], entry.data[CONF_PORT])
    entry.runtime_data = client

    _undo_shared_device(hass, entry)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, **_device_fields(entry))

    sync = HomeSync(hass, entry, client)
    sync.rebuild()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = sync

    async def on_connect() -> None:
        # Home Assistant holds the configuration; the board follows it
        await client.set_actions(entry_actions(entry))
        await sync.push_all()

    client.set_on_connect(on_connect)

    @callback
    def areas_changed(_event) -> None:
        sync.rebuild()
        entry.async_create_task(hass, sync.push_all())

    @callback
    def moved(event) -> None:  # an entity or device got another area
        if "area_id" in (event.data.get("changes") or {}):
            areas_changed(event)

    entry.async_on_unload(hass.bus.async_listen(ar.EVENT_AREA_REGISTRY_UPDATED, areas_changed))
    entry.async_on_unload(hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, moved))
    entry.async_on_unload(hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, moved))
    # at startup heaters and weather have no state yet: build the house again once HA is up
    @callback
    def started(_hass: HomeAssistant) -> None:
        areas_changed(None)

    entry.async_on_unload(async_at_started(hass, started))
    entry.async_on_unload(sync.stop)

    @callback
    def on_message(msg: dict) -> None:
        if msg.get("type") == "gesture":
            hass.bus.async_fire(EVENT_GESTURE, {
                "device_id": device.id,
                "gesture": msg["gesture"],
                "x": msg.get("x"),
                "y": msg.get("y"),
                "action": msg.get("action"),
            })
        elif msg.get("type") == "room_action":
            entry.async_create_task(hass, sync.on_room_action(msg))

    entry.async_on_unload(client.add_listener(on_message))
    entry.async_create_background_task(hass, client.run(), f"{DOMAIN} {entry.data[CONF_HOST]}")
    entry.async_on_unload(entry.add_update_listener(_options_updated))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _undo_shared_device(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove our identifier from devices of other integrations.

    Version 0.1.0 tried to share the voice satellite's ESPHome device (same Wi-Fi MAC), which
    HA no longer supports (a device belongs to one config entry), and left our identifier on
    that device. Since then this integration has a device of its own.
    """
    reg = dr.async_get(hass)
    ident = (DOMAIN, entry.unique_id or "")
    for dev in list(reg.devices):
        if ident in dev.identifiers and dev.config_entry_id != entry.entry_id:
            reg.async_update_device(dev.id, new_identifiers=dev.identifiers - {ident})


async def _options_updated(hass: HomeAssistant, entry: MuiBoardConfigEntry) -> None:
    await entry.runtime_data.set_actions(entry_actions(entry))
    sync: HomeSync = hass.data[DOMAIN][entry.entry_id]
    sync.rebuild()
    await sync.push_all()


async def async_unload_entry(hass: HomeAssistant, entry: MuiBoardConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    await entry.runtime_data.stop()
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return ok
