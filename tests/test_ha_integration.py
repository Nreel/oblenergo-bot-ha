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

#: A payload with an active outage — the shape `GET /api/ha` answers.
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


def test_outage_payload_maps_to_state_attributes_and_binary():
    mapped = api_mapping.map_ha_payload(OUTAGE_PAYLOAD)
    assert mapped.state == "planned"
    assert mapped.outage_active is True
    # Every field except `status` passes through verbatim.
    assert mapped.attributes == {k: v for k, v in OUTAGE_PAYLOAD.items() if k != "status"}
    # The mapping behaves as the plain 3-tuple (state, attributes, on/off).
    state, attributes, outage_active = mapped
    assert (state, attributes, outage_active) == ("planned", mapped.attributes, True)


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
    assert (empty.state, empty.attributes, empty.outage_active) == (None, {}, False)
    partial = api_mapping.map_ha_payload({"status": "unknown"})
    assert partial.state == "unknown"
    assert partial.outage_active is False
    assert partial.attributes == {}
    # A falsy or null `is_outage` is off, exactly like an absent one.
    assert api_mapping.map_ha_payload({"is_outage": None}).outage_active is False
    assert api_mapping.map_ha_payload({"is_outage": 0}).outage_active is False


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_manifest_matches_folder_and_design():
    manifest = _load_json(INTEGRATION_DIR / "manifest.json")
    assert manifest["domain"] == INTEGRATION_DIR.name
    assert manifest["name"] == "oblenergo-bot"
    assert manifest["config_flow"] is True
    assert manifest["integration_type"] == "service"
    assert manifest["iot_class"] == "cloud_polling"
    assert manifest["documentation"] == "https://github.com/Nreel/oblenergo-bot"
    assert manifest["version"] == "1.0.0"
    assert manifest["requirements"] == []
    assert manifest["dependencies"] == []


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
    assert set(user["data"]) == {"base_url", "scan_interval"}
    assert set(user["data_description"]) == {"base_url", "scan_interval"}
    assert set(strings["config"]["error"]) == {"cannot_connect", "not_oblenergo"}
    assert set(strings["config"]["abort"]) == {"already_configured"}
    init = strings["options"]["step"]["init"]
    assert set(init["data"]) == {"base_url", "scan_interval"}
    assert set(strings["options"]["error"]) == {"cannot_connect", "not_oblenergo"}
    # Entity names for both platforms, under their translation keys.
    assert "outage_status" in strings["entity"]["sensor"]
    assert "outage_active" in strings["entity"]["binary_sensor"]


def test_normalize_base_url_strips_pasted_api_path():
    mod = _load_pure_module("oblenergo_api_mapping_norm", "api_mapping.py")
    assert mod.normalize_base_url("http://h:8280/api/ha") == "http://h:8280"
    assert mod.normalize_base_url(" http://h:8280/api/ha/ ") == "http://h:8280"
    assert mod.normalize_base_url("HTTP://H:8280/API/HA") == "HTTP://H:8280"
    assert mod.normalize_base_url("http://h:8280/") == "http://h:8280"
    assert mod.normalize_base_url("http://h:8280") == "http://h:8280"