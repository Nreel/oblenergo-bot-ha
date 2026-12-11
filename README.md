# oblenergo-bot — Home Assistant integration

Custom integration for **oblenergo-bot**, an outage monitor that polls
oblenergo.kharkiv.ua for scheduled power outages and restriction schedules at
one admin-chosen address (the bot's own repository is private).

This repository is a **thin client**: it never imports the bot, it only polls
`GET {base_url}/api/ha` on a running oblenergo-bot instance, mirrors the JSON
payload into Home Assistant entities, and can POST the bot's refresh trigger
to it via the `oblenergo_bot.refresh` service. The payload carries exactly
the status message, the outage start, the restore ETA, and the bot's own
`error` / `last_fetch_at` diagnostics; missing fields degrade gracefully —
the message and the timestamps to an em dash — never to a crash.

## Entities

One device, **Oblenergo bot**, three info sensors:

| Entity | Kind | Meaning |
|---|---|---|
| `sensor.*_status_message` | sensor | state = a one-line preview of the bot's status message (address echo dropped, word-boundary cut; an em dash when the bot has no text); the full untruncated message as the `text` attribute — click the row (more-info dialog) or use the markdown card of `dashboard/oblenergo.yaml`; attributes: `error`, `last_fetch_at`, `text` |
| `sensor.*_outage_start` | sensor | state = the outage start as a formatted clock time (10.12.2026 16:41), em dash when none; attributes: `error`, `last_fetch_at` |
| `sensor.*_restore_eta` | sensor | state = the restore ETA as a formatted clock time (10.12.2026 16:41), em dash when none; attributes: `error`, `last_fetch_at` |

Every entity carries the bot's `error` and `last_fetch_at` as attributes,
verbatim; the status message also carries the full `text`. Its state is a
one-line preview: Home Assistant rejects entity states longer than 255
characters (falling back to `unknown` on every update), and a wrapped
255-char row is unreadable — so the preview is cut at a word boundary and
the full message lives in the `text` attribute: the row's click (the
more-info dialog) shows it, and `dashboard/oblenergo.yaml` renders it in a
markdown card. When the bot is unreachable, every entity goes `unavailable`
— that is the failure signal.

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
seconds, and — optionally — the refresh token (see below).

Updates arrive as GitHub releases: the Marketplace checks every 6 hours
(custom repositories with a GitHub connection: every 48) and shows each
repository's update entity under Settings → **Updates**. Enable a repository's
**Pre-release** switch only if you want pre-release tags.

**Manual (no Marketplace).** Copy `custom_components/oblenergo_bot` into
`/config/custom_components/` (Samba share add-on drag-and-drop, or any
terminal), restart Home Assistant, then add the integration as above. Updates
mean repeating the copy.

## Triggering a refresh

The bot also answers `POST /api/ha/refresh` with one immediate fetch —
bypassing its manual-refresh cooldown. The integration exposes it as the
**oblenergo_bot.refresh** service:

1. Settings → Devices & services → oblenergo-bot → **Configure** → set the
   refresh token to the same value as the bot's `OBL_HA_REFRESH_TOKEN` in
   its `.env` (the bot answers 404 until that variable is set on its side).
2. Call the service from an automation (or Developer Tools → Services):

```yaml
automation:
  - alias: "Oblenergo: refresh on power change"
    trigger:
      - platform: state
        entity_id: input_boolean.power_outage  # your helper entity
        to: "off"
    action:
      - action: oblenergo_bot.refresh
```

A 401 (token mismatch) or 404 (no `OBL_HA_REFRESH_TOKEN` on the bot)
surfaces as a service error.

## Setup notes

- The config flow validates the URL by actually calling `/api/ha`: a wrong
  endpoint reports `not_oblenergo`, an unreachable host `cannot_connect`.
- The options flow changes the URL, the poll interval, and the refresh token later (entry reload).
- Entity names are translated (English / Ukrainian).
- Entities left over from v1 (`Outage status`, `Outage active`) are orphans
  after the update — delete them via the entity's detail page menu.

## Dashboard

`dashboard/oblenergo.yaml` is a paste-ready view with an entities card listing
the three sensors plus a **Refresh** button that calls `oblenergo_bot.refresh`.
Create a dashboard, open its Raw configuration editor, paste the file, and
adjust the entity-id prefix to your device slug (Developer Tools → States
shows the exact ids).

## Tests

```sh
uv run --extra dev pytest -q
```

The suite pins the pure payload mapping and the JSON artifact shapes
(manifest, strings, translations); it never imports Home Assistant.