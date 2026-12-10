# oblenergo-bot — Home Assistant integration

Custom integration for **oblenergo-bot**, an outage monitor that polls
oblenergo.kharkiv.ua for scheduled power outages and restriction schedules at
one admin-chosen address (the bot's own repository is private).

This repository is a **thin client**: it never imports the bot, it only polls
`GET {base_url}/api/ha?lang=…` on a running oblenergo-bot instance and mirrors
the JSON payload into Home Assistant entities. The payload contract is
documented in the bot's `docs/CONTRACT.md`; missing fields degrade gracefully
— the status word falls back to the raw `status` key, the status message to
an empty state — never to a crash.

## Entities

One device, **Oblenergo bot**:

| Entity | Kind | Meaning |
|---|---|---|
| `sensor.*_outage_status` | sensor | state = the bot's localized status word `status_label` (fallback: the raw `status` key, then `""` when the bot sends neither); the `status_key` attribute carries the raw machine key; attributes carry every other `/api/ha` field verbatim (`address_label`, `outage_start`, `restore_eta`, `registered_at`, `last_fetch_at`, `next_fetch_at`, `error`) |
| `sensor.*_status_message` | sensor | state = the bot's split `status_text`, falling back to `status_label` when the bot sends none (`""` only when it sends neither); attributes carry the rest of the payload verbatim — `status_label`, `status_key`, `placeholder_text`, `history` (the last 10 events, newest first, each with `at`/`kind`/`text`), dates, `error`, fetch times |
| `binary_sensor.*_outage_active` | binary sensor (`problem`) | on = an outage or restriction is active at the address |

The `Outage status` sensor shows the localized human word (for example
`Заплановано` / `Planned`), not the lowercase machine key — the raw key stays
available as the `status_key` attribute.

Fields absent from `/api/ha` reflect the bot's **Displayed fields** settings:
the bot omits the keys whose displayed field is switched off, the HA
attributes simply lack them (undefined), and the entities keep working.

The bot's own errors surface as the `error` attribute on the sensors; when
the bot is unreachable, every entity goes `unavailable` — that is the
failure signal.

### Dashboard snippet

A ready markdown card showing the status blob and the history (adjust the
entity id to your instance):

```yaml
type: markdown
title: Oblenergo bot
content: |
  ### {{ states('sensor.oblenergo_bot_status_message') }}

  {% for h in (state_attr('sensor.oblenergo_bot_status_message', 'history') or []) %}
  - {{ h.at }} · {{ h.kind }} · {{ h.text }}
  {% endfor %}
```

## Install

**Marketplace (recommended, Home Assistant 2026.11+).** Home Assistant now ships
the native **Marketplace** integration (Settings → Marketplace); the old HACS
store is broken on 2026.11 and newer and is not needed. Accept the Marketplace
warning once, then **Add from link** →
`https://github.com/Nreel/oblenergo-bot-ha` (the Marketplace asks you to
connect GitHub via device sign-in — public information only, no token).
Install the **oblenergo-bot** repository, restart if asked, then Settings →
Devices & services → **Add integration → "oblenergo-bot"** → enter the bot's
base URL (e.g. `http://homeassistant.local:8280`), the poll interval in
seconds, and the status language (Ukrainian or English).

Updates arrive as GitHub releases: the Marketplace checks every 6 hours
(custom repositories with a GitHub connection: every 48) and shows each
repository's update entity under Settings → **Updates**. Enable a repository's
**Pre-release** switch only if you want pre-release tags.

**Manual (no Marketplace).** Copy `custom_components/oblenergo_bot` into
`/config/custom_components/` (Samba share add-on drag-and-drop, or any
terminal), restart Home Assistant, then add the integration as above. Updates
mean repeating the copy.

## Setup notes

- The config flow validates the URL by actually calling `/api/ha`: a wrong
  endpoint reports `not_oblenergo`, an unreachable host `cannot_connect`.
- Every poll carries the chosen status language as `?lang=en` (the default)
  or `?lang=uk`, i.e. `GET {base_url}/api/ha?lang=…`; change it later in the
  options flow.
- The options flow changes URL, poll interval, and status language later
  (entry reload).
- Entity names are translated (English / Ukrainian).

## Dashboard

`dashboard/oblenergo.yaml` is a paste-ready view mirroring the bot's web UI
cards — Address, Status, Outage start, Restore ETA, Registered at, Last fetch,
Next fetch — plus a Recent events table built from the `history` attribute.
Create a dashboard, open its Raw configuration editor, paste the file, and
adjust the entity-id prefix to your device slug (Developer Tools → States
shows the exact ids).

The binary sensor is deliberately not part of the view: its `Problem` /
`Normal` wording is Home Assistant's `device_class: problem` convention (on =
a problem is present), and it exists for automations and voice, where On/Off
is the right language. The human-readable surface is this dashboard.

## Tests

```sh
uv run --extra dev pytest -q
```

The suite pins the pure payload mapping and the JSON artifact shapes
(manifest, strings, translations); it never imports Home Assistant.