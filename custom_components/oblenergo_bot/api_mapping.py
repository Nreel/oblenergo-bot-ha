"""Map the bot's `/api/ha` payload onto Home Assistant entity state.

This module is deliberately pure: no `homeassistant` imports, so the repository
test suite (which does not install Home Assistant) can pin the mapping
directly. Only the integration's HA-facing modules (`__init__`,
`config_flow`, `sensor`, `binary_sensor`) touch Home Assistant APIs.

The payload is exactly what `GET {base_url}/api/ha?lang=…` answers (see
`app/routes_api.py::ha_payload` and `docs/CONTRACT.md`). The bot omits keys
whose displayed field is switched off in its web UI, so every key besides
`is_outage`, `error`, and `history` may be absent; the mapping is total and
degrades gracefully:

* the outage-status sensor state is `status_label` (the localized human
  word), falling back to the raw `status` key, falling back to `""`;
* the status-message sensor state is `status_text`, `""` when absent;
* every other field passes through as a sensor attribute untouched (minus
  the state keys), so fields the bot adds later (or drops) need no change
  here;
* the binary sensor is on when `is_outage` is truthy (`False` when absent);
* the raw `status` value is re-exposed as the `status_key` attribute.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final, NamedTuple

#: The payload keys the outage-status state falls back through.
STATUS_KEY: Final = "status"
STATUS_LABEL_KEY: Final = "status_label"
#: The payload key the status-message state is taken from.
STATUS_TEXT_KEY: Final = "status_text"
#: The attribute name the raw `status` value is re-exposed under.
STATUS_KEY_ATTRIBUTE: Final = "status_key"
#: The payload keys whose values become entity states, not attributes.
STATE_KEYS: Final = (STATUS_KEY, STATUS_TEXT_KEY)
#: The payload key the binary sensor's on/off is taken from.
IS_OUTAGE_KEY: Final = "is_outage"


class HaMapping(NamedTuple):
    """One `/api/ha` payload mapped onto entity state."""

    #: The outage-status sensor state: `status_label`, else the raw `status`
    #: key, else `""` (the bot may omit display fields).
    state: str
    #: The status-message sensor state: `status_text`, `""` when absent.
    status_message: str
    #: The raw `status` value, re-exposed as the `status_key` attribute.
    status_key: Any
    #: Every payload field except the state keys, verbatim.
    attributes: dict[str, Any]
    #: The binary sensor state: `is_outage` truthiness.
    outage_active: bool


def outage_status_state(payload: Mapping[str, Any]) -> str:
    """The outage-status sensor state: `status_label` when present and
    non-empty (the localized human word), else the raw `status` key, else
    `""` — the bot omits display fields per its web-UI settings."""
    for key in (STATUS_LABEL_KEY, STATUS_KEY):
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def status_message_state(payload: Mapping[str, Any]) -> str:
    """The status-message sensor state: `status_text` when it is a non-empty
    string (the bot already collapsed the placeholders), else the localized
    `status_label`, else `""` — the state must never read Unknown while the
    bot answers with data."""
    for key in (STATUS_TEXT_KEY, STATUS_LABEL_KEY):
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def sensor_attributes(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Every payload field except the state keys (`status`, `status_text`),
    verbatim — keys and values pass through untouched. Absent keys stay
    absent; nothing is invented. The raw `status` value is re-exposed by the
    sensors as the `status_key` attribute (see `status_sensor_attributes`)."""
    return {key: value for key, value in payload.items() if key not in STATE_KEYS}


def binary_is_on(payload: Mapping[str, Any]) -> bool:
    """True when `is_outage` is truthy; False when it is absent or falsy."""
    return bool(payload.get(IS_OUTAGE_KEY))


#: The endpoint path the bot answers on. Users sometimes paste the full
#: endpoint into the setup form; `normalize_base_url` strips it back off.
API_PATH: Final = "/api/ha"


def api_url(base_url: str, lang: str) -> str:
    """The URL to poll: `/api/ha` with the status language carried as
    `?lang=` — the bot answers the localized fields in that language."""
    return f"{base_url}{API_PATH}?lang={lang}"


def normalize_base_url(url: str) -> str:
    """Reduce a typed URL to the instance base URL: surrounding space and
    trailing slashes go, and so does an accidentally pasted `/api/ha`
    suffix (case-insensitive, repeated)."""
    text = url.strip().rstrip("/")
    while text.lower().endswith(API_PATH):
        text = text[: -len(API_PATH)].rstrip("/")
    return text


def map_ha_payload(payload: Mapping[str, Any]) -> HaMapping:
    """Map one `/api/ha` payload to the entity states, the attributes, and
    the binary on/off."""
    return HaMapping(
        state=outage_status_state(payload),
        status_message=status_message_state(payload),
        status_key=payload.get(STATUS_KEY),
        attributes=sensor_attributes(payload),
        outage_active=binary_is_on(payload),
    )


def status_sensor_attributes(mapping: HaMapping) -> dict[str, Any]:
    """The attribute dict shared by both sensors: the verbatim pass-through
    plus the raw `status` re-exposed as `status_key`."""
    return {**mapping.attributes, STATUS_KEY_ATTRIBUTE: mapping.status_key}