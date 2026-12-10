"""The sensor platform: three info sensors — the status message, the outage
start, and the restore ETA — on the shared `Oblenergo bot` device."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN, OblenergoBotCoordinator, device_info
from .api_mapping import diagnostics, outage_start, restore_eta, status_message


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the three info sensors for one config entry."""
    coordinator: OblenergoBotCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            OblenergoBotStatusMessageSensor(coordinator, entry),
            OblenergoBotOutageStartSensor(coordinator, entry),
            OblenergoBotRestoreEtaSensor(coordinator, entry),
        ]
    )


def _parse_timestamp(value: str | None) -> datetime | None:
    """An ISO timestamp as a `datetime`; `None` when absent or unparseable —
    a bad value must not take the entity down."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


class _OblenergoBotSensorBase(CoordinatorEntity[OblenergoBotCoordinator], SensorEntity):
    """Shared wiring: the device identity, the unique-id suffix, and the
    `error` / `last_fetch_at` attributes."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: OblenergoBotCoordinator,
        entry: ConfigEntry,
        unique_id_suffix: str,
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}-{entry.entry_id}-{unique_id_suffix}"
        self._attr_device_info = device_info(entry)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """`error` and `last_fetch_at`, verbatim from the payload."""
        payload: dict[str, Any] | None = self.coordinator.data
        return diagnostics(payload) if payload is not None else None


class OblenergoBotStatusMessageSensor(_OblenergoBotSensorBase):
    """The bot's status message text; `""` until the bot reports a message."""

    _attr_translation_key = "status_message"
    _attr_icon = "mdi:text-long"

    def __init__(self, coordinator: OblenergoBotCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "status-message")

    @property
    def native_value(self) -> str | None:
        """The status text; unknown until the first successful poll."""
        payload: dict[str, Any] | None = self.coordinator.data
        return status_message(payload) if payload is not None else None


class OblenergoBotOutageStartSensor(_OblenergoBotSensorBase):
    """When the outage starts, as reported by the bot."""

    _attr_translation_key = "outage_start"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:clock-start"

    def __init__(self, coordinator: OblenergoBotCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "outage-start")

    @property
    def native_value(self) -> datetime | None:
        """The outage start; unknown until the bot reports one."""
        payload: dict[str, Any] | None = self.coordinator.data
        return _parse_timestamp(outage_start(payload)) if payload is not None else None


class OblenergoBotRestoreEtaSensor(_OblenergoBotSensorBase):
    """When power is expected back, as reported by the bot."""

    _attr_translation_key = "restore_eta"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:clock-end"

    def __init__(self, coordinator: OblenergoBotCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "restore-eta")

    @property
    def native_value(self) -> datetime | None:
        """The restore ETA; unknown until the bot reports one."""
        payload: dict[str, Any] | None = self.coordinator.data
        return _parse_timestamp(restore_eta(payload)) if payload is not None else None