# oblenergo-bot — Home Assistant integration

Custom integration for **oblenergo-bot**, an outage monitor that polls
oblenergo.kharkiv.ua for scheduled power outages and restriction schedules at
one admin-chosen address (the bot's own repository is private).

This repository is a **thin client**: it never imports the bot, it only polls
`GET {base_url}/api/ha` on a running oblenergo-bot instance and mirrors the
JSON payload into Home Assistant entities. The payload contract is documented
in the bot's `docs/CONTRACT.md`; missing fields degrade to empty attributes,
never to a crash.

## Entities

One device, **Oblenergo bot**:

| Entity | Kind | Meaning |
|---|---|---|
| `sensor.*_outage_status` | sensor | state = the bot's raw `status` key; attributes carry every `/api/ha` field (`address_label`, `outage_start`, `restore_eta`, `registered_at`, `last_fetch_at`, `next_fetch_at`, `error`) |
| `binary_sensor.*_outage_active` | binary sensor (`problem`) | on = an outage or restriction is active at the address |

Pull-only: if the bot is unreachable both entities go `unavailable` — that is
the failure signal.

## Install

**HACS (recommended).** HACS → ⋮ → Custom repositories → add
`https://github.com/Nreel/oblenergo-bot-ha`, category **Integration** →
install **oblenergo-bot** → restart Home Assistant → Settings → Devices &
Services → **Add Integration → "oblenergo-bot"** → enter the bot's base URL
(e.g. `http://homeassistant.local:8280`) and the poll interval in seconds.
Future updates appear in HACS like any other integration.

**Manual (no HACS).** Copy `custom_components/oblenergo_bot` into
`/config/custom_components/` (Samba share add-on drag-and-drop, or any
terminal), restart Home Assistant, then add the integration as above.

## Setup notes

- The config flow validates the URL by actually calling `/api/ha`: a wrong
  endpoint reports `not_oblenergo`, an unreachable host `cannot_connect`.
- The options flow changes URL and poll interval later (entry reload).
- Entity names are translated (English / Ukrainian).

## Tests

```sh
uv run --extra dev pytest -q
```

The suite pins the pure payload mapping and the JSON artifact shapes
(manifest, strings, translations); it never imports Home Assistant.
