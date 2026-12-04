"""The message to show on the board (sent with the "Show message" button)."""

from __future__ import annotations

from homeassistant.components.text import TextEntity, TextMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import MuiBoardConfigEntry, device_info

MAX_CHARS = 160  # four lines on the display


async def async_setup_entry(hass: HomeAssistant, entry: MuiBoardConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([Message(entry)])


class Message(TextEntity, RestoreEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "message"
    _attr_icon = "mdi:message-text-outline"
    _attr_mode = TextMode.TEXT
    _attr_native_min = 0
    _attr_native_max = MAX_CHARS
    _attr_should_poll = False

    def __init__(self, entry: MuiBoardConfigEntry) -> None:
        self._client = entry.runtime_data
        self._attr_unique_id = f"{entry.unique_id}_message"
        self._attr_device_info = device_info(entry)
        self._attr_native_value = ""

    async def async_added_to_hass(self) -> None:
        if (last := await self.async_get_last_state()) is not None and last.state not in ("unknown", "unavailable"):
            self._attr_native_value = last.state[:MAX_CHARS]
        self._client.message = self._attr_native_value

    async def async_set_value(self, value: str) -> None:
        self._attr_native_value = self._client.message = value
        self.async_write_ha_state()
