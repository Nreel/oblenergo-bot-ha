"""The binary-sensor platform: `is_outage` as a problem binary sensor."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN, OblenergoBotCoordinator, device_info
from .api_mapping import HaMapping


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the outage-active binary sensor for one config entry."""
    coordinator: OblenergoBotCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([OblenergoBotOutageActiveBinarySensor(coordinator, entry)])


class OblenergoBotOutageActiveBinarySensor(
    CoordinatorEntity[OblenergoBotCoordinator], BinarySensorEntity
):
    """On while the bot reports an active outage (`is_outage` truthy)."""

    _attr_has_entity_name = True
    _attr_translation_key = "outage_active"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: OblenergoBotCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}-{entry.entry_id}-outage-active"
        self._attr_device_info = device_info(entry)

    @property
    def is_on(self) -> bool | None:
        """On during an outage; unknown until the first successful poll."""
        data: HaMapping | None = self.coordinator.data
        return data.outage_active if data else None