"""Map the bot's `/api/ha` payload onto Home Assistant entity state.

This module is deliberately pure: no `homeassistant` imports, so the repository
test suite (which does not install Home Assistant) can pin the mapping
directly. Only the integration's HA-facing modules (`__init__`,
`config_flow`, `sensor`, `binary_sensor`) touch Home Assistant APIs.

The payload is exactly what `GET {base_url}/api/ha` answers (see
`app/routes_api.py::ha_payload` and `docs/CONTRACT.md`): a JSON object whose
keys follow the bot's show-flag configuration — `status`, `is_outage`,
`address_label`, `outage_start`, `restore_eta`, `registered_at`,
`last_fetch_at`, `error`, and `next_fetch_at` when the bot shows it. The
mapping is verbatim and total:

* the sensor state is the `status` key, unchanged (`None` when absent);
* every other field passes through as a sensor attribute untouched, so
  fields the bot adds later (or drops) need no change here;
* the binary sensor is on when `is_outage` is truthy (`False` when absent).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final, NamedTuple

#: The payload key the sensor state is taken from, verbatim.
STATUS_KEY: Final = "status"
#: The payload key the binary sensor's on/off is taken from.
IS_OUTAGE_KEY: Final = "is_outage"


class HaMapping(NamedTuple):
    """One `/api/ha` payload mapped onto entity state."""

    #: The sensor state: the `status` key verbatim, `None` when absent.
    state: str | None
    #: Every payload field except `status`, verbatim.
    attributes: dict[str, Any]
    #: The binary sensor state: `is_outage` truthiness.
    outage_active: bool


def sensor_state(payload: Mapping[str, Any]) -> str | None:
    """The `status` key verbatim; `None` when the payload lacks it."""
    return payload.get(STATUS_KEY)


def sensor_attributes(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Every payload field except `status`, verbatim — keys and values pass
    through untouched. Absent keys stay absent; nothing is invented."""
    return {key: value for key, value in payload.items() if key != STATUS_KEY}


def binary_is_on(payload: Mapping[str, Any]) -> bool:
    """True when `is_outage` is truthy; False when it is absent or falsy."""
    return bool(payload.get(IS_OUTAGE_KEY))


#: The endpoint path the bot answers on. Users sometimes paste the full
#: endpoint into the setup form; `normalize_base_url` strips it back off.
API_PATH: Final = "/api/ha"


def normalize_base_url(url: str) -> str:
    """Reduce a typed URL to the instance base URL: surrounding space and
    trailing slashes go, and so does an accidentally pasted `/api/ha`
    suffix (case-insensitive, repeated)."""
    text = url.strip().rstrip("/")
    while text.lower().endswith(API_PATH):
        text = text[: -len(API_PATH)].rstrip("/")
    return text


def map_ha_payload(payload: Mapping[str, Any]) -> HaMapping:
    """Map one `/api/ha` payload to (sensor state, sensor attributes, binary on/off)."""
    return HaMapping(
        state=sensor_state(payload),
        attributes=sensor_attributes(payload),
        outage_active=binary_is_on(payload),
    )