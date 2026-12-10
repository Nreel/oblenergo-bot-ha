"""The sensor platform: the bot's status word and status message as text sensors."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN, OblenergoBotCoordinator, device_info
from .api_mapping import HaMapping, status_sensor_attributes


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the outage-status and status-message sensors for one config entry."""
    coordinator: OblenergoBotCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            OblenergoBotStatusSensor(coordinator, entry),
            OblenergoBotStatusMessageSensor(coordinator, entry),
        ]
    )


class OblenergoBotStatusSensor(CoordinatorEntity[OblenergoBotCoordinator], SensorEntity):
    """The bot's localized outage status word, with every `/api/ha` field as
    an attribute — the raw machine key travels as `status_key`."""

    _attr_has_entity_name = True
    _attr_translation_key = "outage_status"
    _attr_icon = "mdi:transmission-tower-off"

    def __init__(self, coordinator: OblenergoBotCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}-{entry.entry_id}-outage-status"
        self._attr_device_info = device_info(entry)

    @property
    def native_value(self) -> str | None:
        """The localized status word; unknown until the first successful poll."""
        data: HaMapping | None = self.coordinator.data
        return data.state if data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Every `/api/ha` field except the state keys, plus `status_key`."""
        data: HaMapping | None = self.coordinator.data
        return status_sensor_attributes(data) if data else None


class OblenergoBotStatusMessageSensor(CoordinatorEntity[OblenergoBotCoordinator], SensorEntity):
    """The bot's split status text, with every `/api/ha` field as an
    attribute."""

    _attr_has_entity_name = True
    _attr_translation_key = "status_message"
    _attr_icon = "mdi:text-long"

    def __init__(self, coordinator: OblenergoBotCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}-{entry.entry_id}-status-message"
        self._attr_device_info = device_info(entry)

    @property
    def native_value(self) -> str | None:
        """The status text; unknown until the first successful poll."""
        data: HaMapping | None = self.coordinator.data
        return data.status_message if data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Every `/api/ha` field except the state keys, plus `status_key`."""
        data: HaMapping | None = self.coordinator.data
        return status_sensor_attributes(data) if data else None