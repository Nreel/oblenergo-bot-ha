"""The oblenergo-bot Home Assistant custom integration.

Polls `GET {base_url}/api/ha` from a self-hosted oblenergo-bot instance and
exposes it as three info sensors on one device — the status message, the
outage start, and the restore ETA — each carrying the bot's `error` and
`last_fetch_at` as its only attributes. Polling is pull-only: when the bot
is down the entities go `unavailable`, which is the failure signal. The
`oblenergo_bot.refresh` service additionally POSTs the bot's refresh trigger
on demand.
"""

from __future__ import annotations

import json
import logging
from datetime import timedelta
from pathlib import Path
from typing import Any, Final

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api_mapping import api_url, refresh_url

DOMAIN: Final = "oblenergo_bot"
CONF_BASE_URL: Final = "base_url"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_REFRESH_TOKEN: Final = "refresh_token"
DEFAULT_SCAN_INTERVAL_S: Final = 60
#: A single `/api/ha` poll must answer within this many seconds.
REQUEST_TIMEOUT_S: Final = 15
#: The header carrying the refresh token on `POST /api/ha/refresh`; the bot
#: compares it against its own `OBL_HA_REFRESH_TOKEN`.
HEADER_REFRESH_TOKEN: Final = "X-Obl-Refresh-Token"
PLATFORMS: Final[list[Platform]] = [Platform.SENSOR]

_LOGGER = logging.getLogger(__name__)


def manifest_version() -> str:
    """The `version` from this integration's manifest.json; "" when unreadable."""
    try:
        manifest = json.loads((Path(__file__).parent / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return str(manifest.get("version", ""))


def device_info(entry: ConfigEntry) -> DeviceInfo:
    """The device shared by every entity of one config entry."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name="Oblenergo bot",
        manufacturer="oblenergo-bot",
        model="HA integration",
        sw_version=manifest_version(),
    )


class OblenergoBotCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls the bot's `/api/ha` and keeps the raw payload for the entities.

    Any network, HTTP, or JSON problem becomes `UpdateFailed`, which takes the
    entities `unavailable` until the next successful poll.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        session: aiohttp.ClientSession,
        base_url: str,
        scan_interval_s: int,
    ) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(seconds=scan_interval_s))
        self.base_url = base_url
        self.session = session
        self._logged_first = False

    def _fail(self, reason: str) -> UpdateFailed:
        """Log the failure reason, then build the `UpdateFailed` to raise."""
        _LOGGER.warning("oblenergo-bot: update failed — %s", reason)
        return UpdateFailed(reason)

    async def _async_update_data(self) -> dict[str, Any]:
        url = api_url(self.base_url)
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_S)
        try:
            async with self.session.get(url, timeout=timeout) as resp:
                if resp.status != 200:
                    raise self._fail(f"oblenergo-bot answered HTTP {resp.status} for {url}")
                payload: object = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise self._fail(f"error talking to oblenergo-bot at {url}: {err}") from err
        except ValueError as err:
            raise self._fail(f"invalid JSON from oblenergo-bot at {url}: {err}") from err
        if not isinstance(payload, dict):
            raise self._fail(f"expected a JSON object from {url}")
        if not self._logged_first:
            self._logged_first = True
            status_text = payload.get("status_text")
            _LOGGER.info(
                "oblenergo-bot: first payload keys=%s status_text_len=%s",
                sorted(payload),
                len(status_text) if isinstance(status_text, str) else 0,
            )
        return payload


def _entry_settings(entry: ConfigEntry) -> tuple[str, int, str]:
    """The effective (base URL, poll interval in seconds, refresh token):
    options override the entry data. Only the known keys are read, so
    entries saved by earlier versions (no refresh-token key, extra keys
    such as the status language) load fine."""
    merged = {**entry.data, **entry.options}
    return (
        str(merged[CONF_BASE_URL]).rstrip("/"),
        int(merged[CONF_SCAN_INTERVAL]),
        str(merged.get(CONF_REFRESH_TOKEN, "")).strip(),
    )


async def _async_post_refresh(session: aiohttp.ClientSession, url: str, token: str) -> str | None:
    """POST the refresh trigger; `None` on success, else the failure message
    (the caller logs and collects it)."""
    timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_S)
    try:
        async with session.post(url, headers={HEADER_REFRESH_TOKEN: token}, timeout=timeout) as resp:
            if resp.status == 401:
                return "token mismatch — the bot's OBL_HA_REFRESH_TOKEN differs from the configured one"
            if resp.status == 404:
                return "the bot has no OBL_HA_REFRESH_TOKEN set — the trigger is disabled on the bot side"
            if resp.status != 200:
                return f"oblenergo-bot answered HTTP {resp.status} for {url}"
            payload: object = await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError) as err:
        return f"error talking to oblenergo-bot at {url}: {err}"
    except ValueError as err:
        return f"invalid JSON from oblenergo-bot at {url}: {err}"
    if not isinstance(payload, dict) or payload.get("ok") is not True:
        return f"unexpected reply from oblenergo-bot at {url}"
    return None


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up oblenergo-bot from a config entry."""
    base_url, scan_interval_s, _refresh_token = _entry_settings(entry)
    session = aiohttp.ClientSession()
    coordinator = OblenergoBotCoordinator(hass, session, base_url, scan_interval_s)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    try:
        await coordinator.async_config_entry_first_refresh()
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        await session.close()
        hass.data[DOMAIN].pop(entry.entry_id, None)
        raise
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    if not hass.services.has_service(DOMAIN, "refresh"):
        async def _async_handle_refresh(call: ServiceCall) -> None:
            """POST the refresh trigger to every configured oblenergo-bot;
            raise only when no entry could be refreshed at all."""
            entries = hass.config_entries.async_entries(DOMAIN)
            if not entries:
                raise HomeAssistantError("oblenergo-bot: no configured entry")
            errors: list[str] = []
            for config_entry in entries:
                base_url, _interval_s, token = _entry_settings(config_entry)
                url = refresh_url(base_url)
                if not token:
                    errors.append(
                        "refresh token is not configured — set it in the integration's"
                        " Configure options (it must equal the bot's OBL_HA_REFRESH_TOKEN)"
                    )
                    continue
                stored = hass.data.get(DOMAIN, {}).get(config_entry.entry_id)
                if isinstance(stored, OblenergoBotCoordinator):
                    error = await _async_post_refresh(stored.session, url, token)
                else:
                    async with aiohttp.ClientSession() as one_shot:
                        error = await _async_post_refresh(one_shot, url, token)
                if error is None:
                    _LOGGER.info("oblenergo-bot: refresh triggered")
                    continue
                _LOGGER.error("oblenergo-bot: refresh failed — %s", error)
                errors.append(error)
            if len(errors) == len(entries):
                raise HomeAssistantError("oblenergo-bot: refresh failed — " + "; ".join(errors))
        hass.services.async_register(DOMAIN, "refresh", _async_handle_refresh)
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the entry so the coordinator picks up a changed URL or interval."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry: platforms first, then the HTTP session."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: OblenergoBotCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.session.close()
    return unload_ok