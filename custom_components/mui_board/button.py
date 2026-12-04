"""Show the message (the "Message" text) on the board until someone touches it."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import MuiBoardConfigEntry, device_info

SHOW_S = 3600  # at most an hour; a touch on the wood ends it


async def async_setup_entry(hass: HomeAssistant, entry: MuiBoardConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([ShowMessage(entry)])


class ShowMessage(ButtonEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "show_message"
    _attr_icon = "mdi:message-arrow-right-outline"
    _attr_should_poll = False

    def __init__(self, entry: MuiBoardConfigEntry) -> None:
        self._client = entry.runtime_data
        self._attr_unique_id = f"{entry.unique_id}_show_message"
        self._attr_device_info = device_info(entry)

    @property
    def available(self) -> bool:
        return self._client.connected

    async def async_press(self) -> None:
        await self._client.show_text(self._client.message, SHOW_S)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._client.add_listener(self._on_message))

    @callback
    def _on_message(self, msg: dict) -> None:
        if msg.get("type") in ("hello", "connection"):
            self.async_write_ha_state()
