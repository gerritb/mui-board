"""Display brightness of the LED matrix behind the wood."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import MuiBoardConfigEntry, device_info


async def async_setup_entry(hass: HomeAssistant, entry: MuiBoardConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([DisplayBrightness(entry), Volume(entry)])


class DisplayBrightness(NumberEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "display_brightness"
    _attr_native_min_value = 1
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:brightness-6"
    _attr_should_poll = False

    def __init__(self, entry: MuiBoardConfigEntry) -> None:
        self._client = entry.runtime_data
        self._attr_unique_id = f"{entry.unique_id}_display_brightness"
        self._attr_device_info = device_info(entry)

    @property
    def available(self) -> bool:
        return self._client.connected

    @property
    def native_value(self) -> float | None:
        return self._client.config.get("brightness")

    async def async_set_native_value(self, value: float) -> None:
        await self._client.set_brightness(int(value))

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._client.add_listener(self._on_message))

    @callback
    def _on_message(self, msg: dict) -> None:
        if msg.get("type") in ("config", "hello", "connection"):
            self.async_write_ha_state()


class Volume(NumberEntity):
    """LVA's shared volume (the same one as its media player entity), 0-100 %."""

    _attr_has_entity_name = True
    _attr_translation_key = "volume"
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:volume-high"
    _attr_should_poll = False

    def __init__(self, entry: MuiBoardConfigEntry) -> None:
        self._client = entry.runtime_data
        self._attr_unique_id = f"{entry.unique_id}_volume"
        self._attr_device_info = device_info(entry)

    @property
    def available(self) -> bool:
        return self._client.connected and self._client.assist.get("volume") is not None

    @property
    def native_value(self) -> float | None:
        v = self._client.assist.get("volume")
        return None if v is None else round(v * 100)

    async def async_set_native_value(self, value: float) -> None:
        await self._client.set_volume(int(value))

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._client.add_listener(self._on_message))

    @callback
    def _on_message(self, msg: dict) -> None:
        if msg.get("type") in ("assist", "hello", "connection"):
            self.async_write_ha_state()
