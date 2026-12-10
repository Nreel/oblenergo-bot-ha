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

#: A pre-1.1.0 payload (no `status_label` / `status_text` / `history`) — the
#: shape older bots answer; the mapping must degrade gracefully.
OUTAGE_PAYLOAD: dict[str, Any] = {
    "status": "planned",
    "is_outage": True,
    "address_label": "Дніпро м. (Дніпроп. обл.) / Набережне шосе / 5 буд.",
    "outage_start": "2026-12-10T08:00:00+02:00",
    "restore_eta": "2026-12-10T14:00:00+02:00",
    "registered_at": "2026-12-08T19:30:00+02:00",
    "last_fetch_at": "2026-12-10T09:00:00+02:00",
    "error": None,
    "next_fetch_at": "2026-12-10T09:05:00+02:00",
}

#: No known outage, but the last fetch failed — `error` carries the message.
NO_OUTAGE_PAYLOAD: dict[str, Any] = {
    "status": "none",
    "is_outage": False,
    "address_label": "Дніпро м. (Дніпроп. обл.) / Набережне шосе / 5 буд.",
    "outage_start": None,
    "restore_eta": None,
    "registered_at": None,
    "last_fetch_at": "2026-12-10T09:00:00+02:00",
    "error": "The address lists could not be loaded — please try again.",
    "next_fetch_at": "2026-12-10T09:05:00+02:00",
}

#: The v1.1.0 contract payload — `GET /api/ha?lang=…` answers with the
#: localized fields; `history` is newest-first.
CONTRACT_PAYLOAD: dict[str, Any] = {
    "status": "planned",
    "status_label": "Заплановано",
    "status_text": "Відключення заплановано на 10 грудня, 08:00–14:00.",
    "placeholder_text": "",
    "history": [
        {"at": "2026-12-10T09:00:00+02:00", "kind": "fetch", "text": "Дані оновлено"},
        {"at": "2026-12-10T08:00:00+02:00", "kind": "outage", "text": "Заплановано відключення 08:00–14:00"},
    ],
    "is_outage": True,
    "address_label": "Дніпро м. (Дніпроп. обл.) / Набережне шосе / 5 буд.",
    "outage_start": "2026-12-10T08:00:00+02:00",
    "restore_eta": "2026-12-10T14:00:00+02:00",
    "registered_at": "2026-12-08T19:30:00+02:00",
    "last_fetch_at": "2026-12-10T09:00:00+02:00",
    "error": None,
    "next_fetch_at": "2026-12-10T09:05:00+02:00",
}


def test_outage_payload_maps_to_state_attributes_and_binary():
    mapped = api_mapping.map_ha_payload(OUTAGE_PAYLOAD)
    assert mapped.state == "planned"
    assert mapped.outage_active is True
    # Every field except the state keys passes through verbatim.
    assert mapped.attributes == {k: v for k, v in OUTAGE_PAYLOAD.items() if k != "status"}
    # The mapping behaves as the plain tuple (state, message, status key,
    # attributes, on/off).
    state, message, status_key, attributes, outage_active = mapped
    assert (state, message, status_key, attributes, outage_active) == (
        "planned",
        "",
        "planned",
        mapped.attributes,
        True,
    )


def test_no_outage_payload_keeps_error_and_dates_verbatim():
    mapped = api_mapping.map_ha_payload(NO_OUTAGE_PAYLOAD)
    assert mapped.state == "none"
    assert mapped.outage_active is False
    assert mapped.attributes["error"] == NO_OUTAGE_PAYLOAD["error"]
    assert mapped.attributes["is_outage"] is False
    assert mapped.attributes["next_fetch_at"] == NO_OUTAGE_PAYLOAD["next_fetch_at"]
    assert "status" not in mapped.attributes


def test_missing_keys_are_total():
    empty = api_mapping.map_ha_payload({})
    # With neither `status_label` nor `status` the state is the empty string.
    assert (empty.state, empty.attributes, empty.outage_active) == ("", {}, False)
    partial = api_mapping.map_ha_payload({"status": "unknown"})
    assert partial.state == "unknown"
    assert partial.outage_active is False
    assert partial.attributes == {}
    # A falsy or null `is_outage` is off, exactly like an absent one.
    assert api_mapping.map_ha_payload({"is_outage": None}).outage_active is False
    assert api_mapping.map_ha_payload({"is_outage": 0}).outage_active is False


def test_outage_status_state_prefers_label_then_status_key():
    # The localized human word wins when present…
    assert api_mapping.outage_status_state({"status_label": "Заплановано", "status": "planned"}) == "Заплановано"
    # …the raw machine key is the fallback when it is absent…
    assert api_mapping.outage_status_state({"status": "planned"}) == "planned"
    # …and an empty label falls through to it just the same.
    assert api_mapping.outage_status_state({"status_label": "", "status": "planned"}) == "planned"
    # With neither — the bot omits display fields per its settings — the
    # state is the empty string, never None.
    assert api_mapping.outage_status_state({"status_label": ""}) == ""
    assert api_mapping.outage_status_state({}) == ""


def test_status_message_state_is_text_or_empty():
    assert api_mapping.status_message_state({"status_text": "Світло з'явиться о 14:00."}) == "Світло з'явиться о 14:00."
    assert api_mapping.status_message_state({}) == ""
    assert api_mapping.status_message_state({"status_text": ""}) == ""
    assert api_mapping.status_message_state({"status_text": "", "status_label": "Планове"}) == "Планове"
    assert api_mapping.status_message_state({"status_label": "Planned"}) == "Planned"
    assert api_mapping.status_message_state({"status_text": None}) == ""


def test_contract_payload_maps_to_both_sensor_states():
    mapped = api_mapping.map_ha_payload(CONTRACT_PAYLOAD)
    assert mapped.state == CONTRACT_PAYLOAD["status_label"]
    assert mapped.status_message == CONTRACT_PAYLOAD["status_text"]
    assert mapped.status_key == "planned"
    assert mapped.outage_active is True
    # The state keys are not attributes; everything else passes through.
    assert mapped.attributes == {k: v for k, v in CONTRACT_PAYLOAD.items() if k not in ("status", "status_text")}
    # The history passes through untouched, newest-first.
    assert mapped.attributes["history"] == CONTRACT_PAYLOAD["history"]
    assert mapped.attributes["placeholder_text"] == ""


def test_sensor_attributes_carry_the_status_key():
    mapped = api_mapping.map_ha_payload(OUTAGE_PAYLOAD)
    attributes = api_mapping.status_sensor_attributes(mapped)
    assert attributes["status_key"] == "planned"
    assert attributes["address_label"] == OUTAGE_PAYLOAD["address_label"]
    assert "status" not in attributes
    assert "status_text" not in attributes


def test_api_url_carries_the_lang_option():
    assert api_mapping.api_url("http://h:8280", "uk") == "http://h:8280/api/ha?lang=uk"
    assert api_mapping.api_url("http://h:8280", "en") == "http://h:8280/api/ha?lang=en"


def test_manifest_matches_folder_and_design():
    manifest = _load_json(INTEGRATION_DIR / "manifest.json")
    assert manifest["domain"] == INTEGRATION_DIR.name
    assert manifest["name"] == "oblenergo-bot"
    assert manifest["config_flow"] is True
    assert manifest["integration_type"] == "service"
    assert manifest["iot_class"] == "cloud_polling"
    assert manifest["documentation"] == "https://github.com/Nreel/oblenergo-bot"
    assert manifest["version"] == "1.1.1"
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
    assert set(user["data"]) == {"base_url", "scan_interval", "lang"}
    assert set(user["data_description"]) == {"base_url", "scan_interval", "lang"}
    assert set(strings["config"]["error"]) == {"cannot_connect", "not_oblenergo"}
    assert set(strings["config"]["abort"]) == {"already_configured"}
    init = strings["options"]["step"]["init"]
    assert set(init["data"]) == {"base_url", "scan_interval", "lang"}
    assert set(strings["options"]["error"]) == {"cannot_connect", "not_oblenergo"}
    # Entity names for both platforms, under their translation keys.
    assert "outage_status" in strings["entity"]["sensor"]
    assert "status_message" in strings["entity"]["sensor"]
    assert "outage_active" in strings["entity"]["binary_sensor"]


def test_normalize_base_url_strips_pasted_api_path():
    mod = _load_pure_module("oblenergo_api_mapping_norm", "api_mapping.py")
    assert mod.normalize_base_url("http://h:8280/api/ha") == "http://h:8280"
    assert mod.normalize_base_url(" http://h:8280/api/ha/ ") == "http://h:8280"
    assert mod.normalize_base_url("HTTP://H:8280/API/HA") == "HTTP://H:8280"
    assert mod.normalize_base_url("http://h:8280/") == "http://h:8280"
    assert mod.normalize_base_url("http://h:8280") == "http://h:8280"