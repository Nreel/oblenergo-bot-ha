"""Map the bot's `/api/ha` payload onto Home Assistant entity data.

This module is deliberately pure: no `homeassistant` imports, so the repository
test suite (which does not install Home Assistant) can pin the mapping
directly. Only the integration's HA-facing modules (`__init__`,
`config_flow`, `sensor`) touch Home Assistant APIs.

The v2 payload is exactly what `GET {base_url}/api/ha` answers:

    {
      "status_text": str,          # the real half, "" when there is none
      "outage_start": str | null,  # ISO timestamp or null
      "restore_eta": str | null,   # ISO timestamp or null
      "error": str | null,         # the bot's own last error, if any
      "last_fetch_at": str,        # ISO timestamp of the last poll
    }

The mapping is total and defensive: a payload missing keys (an older or
mid-deploy bot) degrades gracefully instead of raising.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any, Final

#: The endpoint path the bot answers on. Users sometimes paste the full
#: endpoint into the setup form; `normalize_base_url` strips it back off.
API_PATH: Final = "/api/ha"

#: The endpoint path the bot answers the refresh trigger on: `POST` with
#: the `X-Obl-Refresh-Token` header makes it fetch fresh outage data
#: immediately, bypassing the manual-refresh cooldown.
REFRESH_API_PATH: Final = "/api/ha/refresh"

#: The state for a timestamp the bot has not (yet) reported: an em dash —
#: a plain-text state, never empty, because HA renders `""` as Unknown.
NO_VALUE_DISPLAY: Final = "—"

#: Home Assistant's entity-state ceiling (`homeassistant.const`'s
#: `MAX_LENGTH_STATE_STATE`): a longer state is rejected on every update —
#: the state machine logs the overflow and falls back to `unknown`
#: permanently (home-assistant/core#182927). The bot's Ukrainian status
#: text runs ~400 characters, so the message state must be bounded here.
MAX_STATE_LENGTH: Final = 255

ELLIPSIS: Final = "..."


def fit_state(text: str) -> str:
    """Bound a state string to `MAX_STATE_LENGTH`: unchanged when it fits,
    else cut at the ceiling with a trailing ellipsis (the full text rides
    along as the `text` attribute)."""
    if len(text) <= MAX_STATE_LENGTH:
        return text
    return text[: MAX_STATE_LENGTH - len(ELLIPSIS)].rstrip() + ELLIPSIS


#: The Status message state is a one-line preview: an entities-card row
#: stays readable at this width, and the full message remains one click
#: away (the more-info dialog's `text` attribute) or in the markdown card
#: of `dashboard/oblenergo.yaml`.
PREVIEW_LIMIT: Final = 90

#: The marker the bot's result text uses to begin a schedule segment; the
#: address echo in front of it is constant per install, so the preview
#: starts at the segment instead.
SEGMENT_MARKER: Final = "триває"


def status_preview(payload: Mapping[str, Any]) -> str:
    """The `Status message` sensor state: a one-line preview of the status
    text — the constant address echo dropped, cut at a word boundary inside
    `PREVIEW_LIMIT` with a trailing ellipsis. `""` when the bot has no text;
    the full message rides along as the `text` attribute."""
    text = status_message(payload)
    if not text:
        return ""
    start = text.lower().find(SEGMENT_MARKER)
    if start > 0:
        text = text[start:]
    if len(text) <= PREVIEW_LIMIT:
        return text
    cut = text[: PREVIEW_LIMIT - 1].rfind(" ")
    if cut < PREVIEW_LIMIT // 2:
        cut = PREVIEW_LIMIT - 1
    return text[:cut].rstrip() + "…"


def api_url(base_url: str) -> str:
    """The URL to poll: `{base_url}/api/ha` — the v2 payload carries no
    language option."""
    return f"{base_url}{API_PATH}"


def refresh_url(base_url: str) -> str:
    """The URL to POST the refresh trigger to: `{base_url}/api/ha/refresh`
    — `base_url` is already normalized (see `normalize_base_url`)."""
    return f"{base_url}{REFRESH_API_PATH}"


def normalize_base_url(url: str) -> str:
    """Reduce a typed URL to the instance base URL: surrounding space and
    trailing slashes go, and so does an accidentally pasted `/api/ha`
    suffix (case-insensitive, repeated)."""
    text = url.strip().rstrip("/")
    while text.lower().endswith(API_PATH):
        text = text[: -len(API_PATH)].rstrip("/")
    return text


def status_message(payload: Mapping[str, Any]) -> str:
    """The `Status message` sensor state: `status_text` verbatim, `""` when
    the key is missing, null, or not a string."""
    value = payload.get("status_text")
    return value if isinstance(value, str) else ""


def outage_start(payload: Mapping[str, Any]) -> str | None:
    """The `Outage start` state source: the ISO `outage_start`, `None` when
    absent, null, or empty — unknown until the bot reports an outage."""
    value = payload.get("outage_start")
    return value if isinstance(value, str) and value else None


def restore_eta(payload: Mapping[str, Any]) -> str | None:
    """The `Restore ETA` state source: the ISO `restore_eta`, `None` when
    absent, null, or empty — unknown until the bot reports a restore."""
    value = payload.get("restore_eta")
    return value if isinstance(value, str) and value else None


def _format_display(iso: str | None) -> str:
    """An ISO stamp as a formatted clock time — `10.12.2026 16:41` in the
    stamp's own offset, no time-zone conversion; the em dash for anything
    missing or unparseable."""
    if not iso:
        return NO_VALUE_DISPLAY
    try:
        return datetime.fromisoformat(iso).strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return NO_VALUE_DISPLAY


def outage_start_display(payload: Mapping[str, Any]) -> str:
    """The `Outage start` sensor state: the outage start as a formatted
    clock time (`10.12.2026 08:00`), the em dash when the bot reports
    none."""
    return _format_display(outage_start(payload))


def restore_eta_display(payload: Mapping[str, Any]) -> str:
    """The `Restore ETA` sensor state: the restore ETA as a formatted clock
    time (`10.12.2026 14:00`), the em dash when the bot reports none."""
    return _format_display(restore_eta(payload))


def diagnostics(payload: Mapping[str, Any]) -> dict[str, Any]:
    """The attributes shared by every entity: `error` and `last_fetch_at`
    verbatim from the payload (a missing key stays `None`) — nothing else."""
    return {
        "error": payload.get("error"),
        "last_fetch_at": payload.get("last_fetch_at"),
    }