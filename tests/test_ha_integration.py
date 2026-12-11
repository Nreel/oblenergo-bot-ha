"""The Home Assistant custom integration's pure parts.

The repository test environment does not install Home Assistant, so these
tests never import `homeassistant`: they pin `custom_components/oblenergo_bot/
api_mapping.py` — loaded straight from its file, because importing it through
the package would execute `__init__.py`, which does import HA — and validate
the JSON artifacts (manifest, strings, translations) by shape.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

INTEGRATION_DIR = Path(__file__).resolve().parent.parent / "custom_components" / "oblenergo_bot"


def _load_pure_module(name: str, filename: str) -> Any:
    """Load one file from the integration directory without executing the
    package's `__init__.py` (which imports homeassistant)."""
    path = INTEGRATION_DIR / filename
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


api_mapping = _load_pure_module("oblenergo_bot_api_mapping", "api_mapping.py")

#: The v2 contract payload — `GET /api/ha` answers with exactly these keys.
OUTAGE_PAYLOAD: dict[str, Any] = {
    "status_text": "Відключення заплановано на 10 грудня, 08:00–14:00.",
    "outage_start": "2026-12-10T08:00:00+02:00",
    "restore_eta": "2026-12-10T14:00:00+02:00",
    "error": None,
    "last_fetch_at": "2026-12-10T09:00:00+02:00",
}

#: No outage scheduled, but the last fetch failed — `error` carries the
#: message and both timestamps are null.
NO_OUTAGE_PAYLOAD: dict[str, Any] = {
    "status_text": "",
    "outage_start": None,
    "restore_eta": None,
    "error": "The address lists could not be loaded — please try again.",
    "last_fetch_at": "2026-12-10T09:00:00+02:00",
}


def test_status_message_is_text_or_empty():
    assert api_mapping.status_message(OUTAGE_PAYLOAD) == OUTAGE_PAYLOAD["status_text"]
    # Absent, null, or empty — the state is the empty string, never None.
    assert api_mapping.status_message({}) == ""
    assert api_mapping.status_message({"status_text": ""}) == ""
    assert api_mapping.status_message({"status_text": None}) == ""


def test_outage_start_and_restore_eta_are_iso_or_none():
    assert api_mapping.outage_start(OUTAGE_PAYLOAD) == "2026-12-10T08:00:00+02:00"
    assert api_mapping.restore_eta(OUTAGE_PAYLOAD) == "2026-12-10T14:00:00+02:00"
    # Null, absent, or empty — unknown (None), never a crash.
    assert api_mapping.outage_start(NO_OUTAGE_PAYLOAD) is None
    assert api_mapping.restore_eta(NO_OUTAGE_PAYLOAD) is None
    assert api_mapping.outage_start({}) is None
    assert api_mapping.restore_eta({"restore_eta": None}) is None
    assert api_mapping.restore_eta({"restore_eta": ""}) is None


def test_display_functions_format_clock_times():
    # Formatted clock time — `10.12.2026 16:41`: seconds dropped, the
    # stamp's own offset kept (no time-zone conversion).
    assert api_mapping.outage_start_display(OUTAGE_PAYLOAD) == "10.12.2026 08:00"
    assert api_mapping.restore_eta_display(OUTAGE_PAYLOAD) == "10.12.2026 14:00"
    sample = {"outage_start": "2026-12-10T16:41:43+02:00", "restore_eta": "2026-12-10T16:41:43+02:00"}
    assert api_mapping.outage_start_display(sample) == "10.12.2026 16:41"
    assert api_mapping.restore_eta_display(sample) == "10.12.2026 16:41"


def test_display_functions_fall_back_to_em_dash():
    # Missing, null, empty, or garbage — the em dash, never a crash.
    assert api_mapping.outage_start_display(NO_OUTAGE_PAYLOAD) == "—"
    assert api_mapping.restore_eta_display(NO_OUTAGE_PAYLOAD) == "—"
    assert api_mapping.outage_start_display({}) == "—"
    assert api_mapping.restore_eta_display({"restore_eta": None}) == "—"
    assert api_mapping.restore_eta_display({"restore_eta": ""}) == "—"
    assert api_mapping.outage_start_display({"outage_start": "not-a-date"}) == "—"
    assert api_mapping.restore_eta_display({"restore_eta": 42}) == "—"


def test_status_message_state_is_never_empty():
    # The Status message sensor renders `status_message(payload) or "—"`:
    # a missing or empty status_text becomes the em dash state, never the
    # empty string that HA renders as Unknown.
    for payload in ({}, {"status_text": None}, {"status_text": ""}, NO_OUTAGE_PAYLOAD):
        assert (api_mapping.status_message(payload) or "—") == "—"


def test_fit_state_bounds_long_text_to_ha_limit():
    # HA rejects states longer than 255 characters into a permanent
    # Unknown (home-assistant/core#182927); the bot's ~400-char Ukrainian
    # status text must be cut, never passed through.
    long_text = "Адреса: " + "Триває застосування графіків обмеження споживачів. " * 12
    assert len(long_text) > api_mapping.MAX_STATE_LENGTH
    fitted = api_mapping.fit_state(long_text)
    assert len(fitted) <= api_mapping.MAX_STATE_LENGTH
    assert fitted.endswith("...")
    assert fitted.startswith("Адреса:")


def test_fit_state_leaves_short_text_untouched():
    assert api_mapping.fit_state("10.12.2026 16:41") == "10.12.2026 16:41"
    edge = "x" * api_mapping.MAX_STATE_LENGTH
    assert api_mapping.fit_state(edge) == edge


def test_status_message_state_composition_is_bounded():
    # What the sensor's native_value computes: the message bounded to the
    # state limit; the em dash when the bot has no text.
    payload = dict(OUTAGE_PAYLOAD, status_text="Триває застосування графіків. " * 20)
    state = api_mapping.fit_state(api_mapping.status_message(payload) or "—")
    assert len(state) <= api_mapping.MAX_STATE_LENGTH
    assert state.startswith("Триває")


def test_status_preview_drops_echo_and_cuts_at_word_boundary():
    # The address echo is constant per install: the preview starts at the
    # schedule segment and never spills past PREVIEW_LIMIT.
    echo = "Адреса: Харків м. (Хар. обл.), Хозарський пров., 11 буд. "
    text = (
        echo
        + "Триває застосування графіків обмеження споживачів що почалося "
        "10.12.2026 16:41:43 орієнтовний час включення 10.12.2026 20:41:43"
    )
    payload = dict(OUTAGE_PAYLOAD, status_text=text)
    preview = api_mapping.status_preview(payload)
    assert preview.startswith("Триває")
    assert len(preview) <= api_mapping.PREVIEW_LIMIT
    assert preview.endswith("…")
    assert "Адреса" not in preview


def test_status_preview_keeps_short_text_whole():
    short = "Участь обраної адреси у графіках відключень не виявлена"
    assert api_mapping.status_preview(dict(OUTAGE_PAYLOAD, status_text=short)) == short
    assert api_mapping.status_preview({}) == ""


def test_status_preview_composition_is_bounded():
    # What the sensor's native_value computes: the preview bounded to the
    # state limit; the em dash when the bot has no text.
    payload = dict(OUTAGE_PAYLOAD, status_text="Триває " * 60)
    state = api_mapping.fit_state(api_mapping.status_preview(payload) or "—")
    assert len(state) <= api_mapping.MAX_STATE_LENGTH


def test_diagnostics_carry_error_and_last_fetch_at_verbatim():
    assert api_mapping.diagnostics(OUTAGE_PAYLOAD) == {
        "error": OUTAGE_PAYLOAD["error"],
        "last_fetch_at": OUTAGE_PAYLOAD["last_fetch_at"],
    }
    error_payload = api_mapping.diagnostics(NO_OUTAGE_PAYLOAD)
    assert error_payload["error"] == NO_OUTAGE_PAYLOAD["error"]
    assert error_payload["last_fetch_at"] == NO_OUTAGE_PAYLOAD["last_fetch_at"]
    # A missing key stays None — the attribute set is fixed, nothing else.
    assert api_mapping.diagnostics({}) == {"error": None, "last_fetch_at": None}


def test_mapping_is_total_for_missing_keys():
    # An empty payload degrades every view without raising.
    assert api_mapping.status_message({}) == ""
    assert api_mapping.outage_start({}) is None
    assert api_mapping.restore_eta({}) is None
    assert api_mapping.diagnostics({}) == {"error": None, "last_fetch_at": None}
    # A partially-answering bot: only some keys present.
    partial = {"status_text": "Світло з'явиться о 14:00."}
    assert api_mapping.status_message(partial) == "Світло з'явиться о 14:00."
    assert api_mapping.outage_start(partial) is None
    assert api_mapping.restore_eta(partial) is None


def test_api_url_has_no_lang_option():
    assert api_mapping.api_url("http://h:8280") == "http://h:8280/api/ha"


def test_refresh_url_points_at_the_refresh_endpoint():
    assert api_mapping.refresh_url("http://h:8280") == "http://h:8280/api/ha/refresh"


def test_normalize_base_url_strips_pasted_api_path():
    assert api_mapping.normalize_base_url("http://h:8280/api/ha") == "http://h:8280"
    assert api_mapping.normalize_base_url(" http://h:8280/api/ha/ ") == "http://h:8280"
    assert api_mapping.normalize_base_url("HTTP://H:8280/API/HA") == "HTTP://H:8280"
    assert api_mapping.normalize_base_url("http://h:8280/") == "http://h:8280"
    assert api_mapping.normalize_base_url("http://h:8280") == "http://h:8280"


def test_manifest_matches_folder_and_design():
    manifest = _load_json(INTEGRATION_DIR / "manifest.json")
    assert manifest["domain"] == INTEGRATION_DIR.name
    assert manifest["name"] == "oblenergo-bot"
    assert manifest["config_flow"] is True
    assert manifest["integration_type"] == "service"
    assert manifest["iot_class"] == "cloud_polling"
    assert manifest["documentation"] == "https://github.com/Nreel/oblenergo-bot"
    assert manifest["version"] == "2.1.0"
    assert manifest["requirements"] == []
    assert manifest["dependencies"] == []


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _key_sets(value: Any, prefix: str = "") -> set[str]:
    """Every dotted key path in a JSON structure."""
    if not isinstance(value, dict):
        return {prefix}
    keys: set[str] = set()
    for key, child in value.items():
        keys |= _key_sets(child, f"{prefix}.{key}" if prefix else str(key))
    return keys


def test_strings_and_translations_share_one_key_set():
    strings = _load_json(INTEGRATION_DIR / "strings.json")
    for lang in ("en", "uk"):
        translation = _load_json(INTEGRATION_DIR / "translations" / f"{lang}.json")
        assert _key_sets(translation) == _key_sets(strings), lang


def test_config_flow_fields_and_errors_are_in_strings():
    strings = _load_json(INTEGRATION_DIR / "strings.json")
    user = strings["config"]["step"]["user"]
    assert set(user["data"]) == {"base_url", "scan_interval", "refresh_token"}
    assert set(user["data_description"]) == {"base_url", "scan_interval", "refresh_token"}
    assert set(strings["config"]["error"]) == {"cannot_connect", "not_oblenergo"}
    assert set(strings["config"]["abort"]) == {"already_configured"}
    init = strings["options"]["step"]["init"]
    assert set(init["data"]) == {"base_url", "scan_interval", "refresh_token"}
    assert set(strings["options"]["error"]) == {"cannot_connect", "not_oblenergo"}
    # The three info sensors, under their translation keys; no binary sensor.
    assert set(strings["entity"]["sensor"]) == {"status_message", "outage_start", "restore_eta"}
    assert "binary_sensor" not in strings["entity"]


def test_entity_names_en_and_uk():
    en = _load_json(INTEGRATION_DIR / "translations" / "en.json")["entity"]["sensor"]
    uk = _load_json(INTEGRATION_DIR / "translations" / "uk.json")["entity"]["sensor"]
    assert {entry["name"] for entry in en.values()} == {"Status message", "Outage start", "Restore ETA"}
    assert {entry["name"] for entry in uk.values()} == {
        "Повідомлення статусу",
        "Початок відключення",
        "Орієнтовний час увімкнення",
    }