"""The sensor platform: three info sensors — the status message, the outage
start, and the restore ETA — on the shared `Oblenergo bot` device."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN, OblenergoBotCoordinator, device_info
from .api_mapping import (
    NO_VALUE_DISPLAY,
    diagnostics,
    fit_state,
    outage_start_display,
    restore_eta_display,
    status_message,
)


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
    """The bot's status message text; the em dash until the bot reports one."""

    _attr_translation_key = "status_message"
    _attr_icon = "mdi:text-long"

    def __init__(self, coordinator: OblenergoBotCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "status-message")

    @property
    def native_value(self) -> str:
        """The status text bounded to HA's 255-character state limit; the em
        dash when the bot has no message yet — never the empty string, and
        never over the limit, which the state machine rejects into a
        permanent Unknown (home-assistant/core#182927)."""
        payload: dict[str, Any] | None = self.coordinator.data
        if payload is None:
            return NO_VALUE_DISPLAY
        return fit_state(status_message(payload) or NO_VALUE_DISPLAY)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """`error`/`last_fetch_at` plus the full untruncated message — the
        state carries only the bounded first slice."""
        payload: dict[str, Any] | None = self.coordinator.data
        if payload is None:
            return None
        return diagnostics(payload) | {"text": status_message(payload)}


class OblenergoBotOutageStartSensor(_OblenergoBotSensorBase):
    """When the outage starts, as reported by the bot."""

    _attr_translation_key = "outage_start"
    _attr_icon = "mdi:clock-start"

    def __init__(self, coordinator: OblenergoBotCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "outage-start")

    @property
    def native_value(self) -> str:
        """The outage start as a formatted clock time; the em dash until the
        bot reports one."""
        payload: dict[str, Any] | None = self.coordinator.data
        if payload is None:
            return NO_VALUE_DISPLAY
        return outage_start_display(payload)


class OblenergoBotRestoreEtaSensor(_OblenergoBotSensorBase):
    """When power is expected back, as reported by the bot."""

    _attr_translation_key = "restore_eta"
    _attr_icon = "mdi:clock-end"

    def __init__(self, coordinator: OblenergoBotCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "restore-eta")

    @property
    def native_value(self) -> str:
        """The restore ETA as a formatted clock time; the em dash until the
        bot reports one."""
        payload: dict[str, Any] | None = self.coordinator.data
        if payload is None:
            return NO_VALUE_DISPLAY
        return restore_eta_display(payload)