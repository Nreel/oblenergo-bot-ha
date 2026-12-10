"""The sensor platform: the bot's `status` as a text sensor."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN, OblenergoBotCoordinator, device_info
from .api_mapping import HaMapping


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the outage-status sensor for one config entry."""
    coordinator: OblenergoBotCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([OblenergoBotStatusSensor(coordinator, entry)])


class OblenergoBotStatusSensor(CoordinatorEntity[OblenergoBotCoordinator], SensorEntity):
    """The bot's current `status`, with every `/api/ha` field as an attribute."""

    _attr_has_entity_name = True
    _attr_translation_key = "outage_status"
    _attr_icon = "mdi:transmission-tower-off"

    def __init__(self, coordinator: OblenergoBotCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}-{entry.entry_id}-outage-status"
        self._attr_device_info = device_info(entry)

    @property
    def native_value(self) -> str | None:
        """The `status` key verbatim; unknown until the first successful poll."""
        data: HaMapping | None = self.coordinator.data
        return data.state if data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Every `/api/ha` field except `status`, verbatim."""
        data: HaMapping | None = self.coordinator.data
        return dict(data.attributes) if data else None