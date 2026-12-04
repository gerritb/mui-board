"""Gesture event entity: one event per gesture on the wood, with position and local action."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import MuiBoardConfigEntry, device_info
from .const import GESTURES


async def async_setup_entry(hass: HomeAssistant, entry: MuiBoardConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([GestureEvent(entry)])


class GestureEvent(EventEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "gesture"
    _attr_event_types = GESTURES
    _attr_should_poll = False

    def __init__(self, entry: MuiBoardConfigEntry) -> None:
        self._client = entry.runtime_data
        self._attr_unique_id = f"{entry.unique_id}_gesture"
        self._attr_device_info = device_info(entry)

    @property
    def available(self) -> bool:
        return self._client.connected

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._client.add_listener(self._on_message))

    @callback
    def _on_message(self, msg: dict) -> None:
        if msg.get("type") == "gesture" and msg.get("gesture") in GESTURES:
            self._trigger_event(msg["gesture"], {"x": msg.get("x"), "y": msg.get("y"), "action": msg.get("action")})
            self.async_write_ha_state()
        elif msg.get("type") == "connection":
            self.async_write_ha_state()
