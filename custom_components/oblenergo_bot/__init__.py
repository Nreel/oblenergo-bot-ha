"""The oblenergo-bot Home Assistant custom integration.

Polls `GET {base_url}/api/ha?lang=…` from a self-hosted oblenergo-bot
instance and exposes it as entities: two text sensors — the outage status
word (`status_label`, falling back to the raw `status`) and the status
message (`status_text`), each with every payload field as an attribute —
plus a problem binary sensor for "outage active". Pull-only by design —
when the bot is down the entities go `unavailable`, which is the failure
signal.
"""

from __future__ import annotations

import json
import logging
from datetime import timedelta
from pathlib import Path
from typing import Final

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api_mapping import STATUS_TEXT_KEY, HaMapping, api_url, map_ha_payload

DOMAIN: Final = "oblenergo_bot"
CONF_BASE_URL: Final = "base_url"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_LANG: Final = "lang"
DEFAULT_SCAN_INTERVAL_S: Final = 60
#: The language of the bot's localized status word when an entry does not say.
DEFAULT_LANG: Final = "en"
#: A single `/api/ha` poll must answer within this many seconds.
REQUEST_TIMEOUT_S: Final = 15
PLATFORMS: Final[list[Platform]] = [Platform.SENSOR, Platform.BINARY_SENSOR]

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


class OblenergoBotCoordinator(DataUpdateCoordinator[HaMapping]):
    """Polls the bot's `/api/ha` and maps the payload for the entities.

    Any network, HTTP, or JSON problem becomes `UpdateFailed`, which takes the
    entities `unavailable` until the next successful poll.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        session: aiohttp.ClientSession,
        base_url: str,
        scan_interval_s: int,
        lang: str,
    ) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(seconds=scan_interval_s))
        self.base_url = base_url
        self.session = session
        self.lang = lang
        self._warned_missing_text = False

    async def _async_update_data(self) -> HaMapping:
        url = api_url(self.base_url, self.lang)
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_S)
        try:
            async with self.session.get(url, timeout=timeout) as resp:
                if resp.status != 200:
                    raise UpdateFailed(f"oblenergo-bot answered HTTP {resp.status} for {url}")
                payload: object = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise UpdateFailed(f"error talking to oblenergo-bot at {url}: {err}") from err
        except ValueError as err:
            raise UpdateFailed(f"invalid JSON from oblenergo-bot at {url}: {err}") from err
        if not isinstance(payload, dict):
            raise UpdateFailed(f"expected a JSON object from {url}")
        mapping = map_ha_payload(payload)
        if (
            mapping.status_key
            and not payload.get(STATUS_TEXT_KEY)
            and not self._warned_missing_text
        ):
            self._warned_missing_text = True
            _LOGGER.warning(
                "%s answered without status_text — the bot's DISPLAYED FIELDS "
                "status checkbox is probably off",
                url,
            )
        return mapping


def _entry_settings(entry: ConfigEntry) -> tuple[str, int, str]:
    """The effective (base URL, poll interval in seconds, status language):
    options override the entry data; entries saved before the language field
    existed fall back to the default."""
    merged = {**entry.data, **entry.options}
    return (
        str(merged[CONF_BASE_URL]).rstrip("/"),
        int(merged[CONF_SCAN_INTERVAL]),
        str(merged.get(CONF_LANG, DEFAULT_LANG)),
    )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up oblenergo-bot from a config entry."""
    base_url, scan_interval_s, lang = _entry_settings(entry)
    session = aiohttp.ClientSession()
    coordinator = OblenergoBotCoordinator(hass, session, base_url, scan_interval_s, lang)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    try:
        await coordinator.async_config_entry_first_refresh()
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        await session.close()
        hass.data[DOMAIN].pop(entry.entry_id, None)
        raise
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the entry so the coordinator picks up a changed URL, interval,
    or language."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry: platforms first, then the HTTP session."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: OblenergoBotCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.session.close()
    return unload_ok