"""Config and options flows for the oblenergo-bot custom integration.

Both flows validate the URL for real: they `GET {base_url}/api/ha?lang=…`
(10 s timeout) and accept it only when the answer is a JSON object carrying
the bot's payload keys — otherwise the form re-shows with `cannot_connect`
or `not_oblenergo`.
"""

from __future__ import annotations

import json
from typing import Any, Final

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv

from . import (
    CONF_BASE_URL,
    CONF_LANG,
    CONF_SCAN_INTERVAL,
    DEFAULT_LANG,
    DEFAULT_SCAN_INTERVAL_S,
    DOMAIN,
)
from .api_mapping import api_url, normalize_base_url

#: The bot must answer `GET {base_url}/api/ha?lang=…` within this many seconds.
PROBE_TIMEOUT_S: Final = 10
#: A JSON object lacking this key is not an oblenergo-bot. `is_outage` is
#: always present — the bot omits the other keys per its DISPLAYED FIELDS
#: settings, so they cannot be required here.
REQUIRED_PAYLOAD_KEYS: Final[tuple[str, ...]] = ("is_outage",)
#: The two form errors; both flows share them (see strings.json).
ERROR_CANNOT_CONNECT: Final = "cannot_connect"
ERROR_NOT_OBLENERGO: Final = "not_oblenergo"
#: Bounds for the poll interval, in seconds.
MIN_INTERVAL_S: Final = 10
MAX_INTERVAL_S: Final = 86400
#: The languages the bot can answer the localized status word in.
LANG_CHOICES: Final[tuple[str, ...]] = ("uk", "en")


def _fields_schema(
    default_url: str | None = None,
    default_interval: int = DEFAULT_SCAN_INTERVAL_S,
    default_lang: str = DEFAULT_LANG,
) -> vol.Schema:
    """The form fields; `default_url=None` leaves the URL empty (user step)."""
    url_field = vol.Required(CONF_BASE_URL) if default_url is None else vol.Required(CONF_BASE_URL, default=default_url)
    return vol.Schema(
        {
            url_field: cv.string,
            vol.Required(CONF_SCAN_INTERVAL, default=default_interval): vol.All(
                vol.Coerce(int), vol.Range(min=MIN_INTERVAL_S, max=MAX_INTERVAL_S)
            ),
            vol.Required(CONF_LANG, default=default_lang): vol.In(LANG_CHOICES),
        }
    )


async def _probe_bot(base_url: str, lang: str) -> str | None:
    """`GET {base_url}/api/ha?lang=…`; `None` when it answers like
    oblenergo-bot, otherwise the error key to show on the form."""
    url = api_url(base_url, lang)
    timeout = aiohttp.ClientTimeout(total=PROBE_TIMEOUT_S)
    try:
        async with (
            aiohttp.ClientSession() as session,
            session.get(url, timeout=timeout) as resp,
        ):
            if resp.status != 200:
                return ERROR_NOT_OBLENERGO
            body = await resp.text()
    except (aiohttp.ClientError, TimeoutError):
        return ERROR_CANNOT_CONNECT
    try:
        payload: object = json.loads(body)
    except ValueError:
        return ERROR_NOT_OBLENERGO
    if not isinstance(payload, dict) or any(key not in payload for key in REQUIRED_PAYLOAD_KEYS):
        return ERROR_NOT_OBLENERGO
    return None


def _normalized_url(user_input: dict[str, Any]) -> str:
    """The entered URL reduced to the instance base URL: space and trailing
    slashes go, and so does an accidentally pasted `/api/ha` path (see
    `api_mapping.normalize_base_url`)."""
    return normalize_base_url(str(user_input[CONF_BASE_URL]))


class OblenergoBotConfigFlow(ConfigFlow, domain=DOMAIN):
    """The user step: where oblenergo-bot lives, how often to poll it, and
    which language its status word should come in."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            base_url = _normalized_url(user_input)
            lang = str(user_input[CONF_LANG])
            error = await _probe_bot(base_url, lang)
            if error is None:
                await self.async_set_unique_id(base_url)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="oblenergo-bot",
                    data={
                        CONF_BASE_URL: base_url,
                        CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                        CONF_LANG: lang,
                    },
                )
            errors["base"] = error
        return self.async_show_form(step_id="user", data_schema=_fields_schema(), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Get the options flow for this handler."""
        return OblenergoBotOptionsFlow()


class OblenergoBotOptionsFlow(OptionsFlow):
    """Change the bot URL, the poll interval, and the status language after
    setup."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            base_url = _normalized_url(user_input)
            lang = str(user_input[CONF_LANG])
            error = await _probe_bot(base_url, lang)
            if error is None:
                return self.async_create_entry(
                    data={
                        CONF_BASE_URL: base_url,
                        CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                        CONF_LANG: lang,
                    }
                )
            errors["base"] = error
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init",
            data_schema=_fields_schema(
                default_url=str(current.get(CONF_BASE_URL, "")),
                default_interval=int(current.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_S)),
                default_lang=str(current.get(CONF_LANG, DEFAULT_LANG)),
            ),
            errors=errors,
        )