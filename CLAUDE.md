# CLAUDE.md

Notes for AI helpers (and developers) picking up this repo cold. The
source explains *what* the integration does; this file explains *why
several obvious-looking approaches fail*, and where the canonical
patterns live in `homeassistant/core`.

## Project at a glance

`rf_remote` is a Home Assistant custom integration (currently `v0.2.2`)
that turns user-supplied RF codes into `button` and `switch` entities,
sent through any transmitter that implements the `radio_frequency`
entity platform introduced in HA 2026.5. Transmit-only, OOK modulation
only, raw-timing codes only in v1.

Data flow:

```
ConfigEntry  →  button / switch entity
                       │
                       └── async_press / async_turn_on/off
                              │  builds an OOKCommand
                              ▼
              radio_frequency.async_send_command(hass, transmitter, cmd)
```

One config entry = one logical "RF device" (e.g. "Garage door remote").
Its `data` holds the chosen transmitter + frequency; its `options`
holds the buttons/switches list.

## Local dev setup

A Home Assistant `core` checkout is expected at `../core` (sibling).
The wiring is already in place:

- `core/config/custom_components/rf_remote` is a **symlink** to
  `custom_components/rf_remote/` in this repo. Edits here are picked
  up on the next HA restart.
- `core/config/configuration.yaml` enables `debug` logs for
  `custom_components.rf_remote` and
  `homeassistant.components.radio_frequency`.

Launch (pick one):

- VS Code: open `core/` and run the **Home Assistant** debug config.
- Terminal: `cd ../core && .venv/bin/hass -c config --debug`

Reload semantics: full HA restart is required for **any** Python or
translation change — custom integrations are not hot-reloaded.

Smoke test that the integration still imports against the installed HA
version (does not need a running HA):

```bash
cd ../core && .venv/bin/python -c "import sys; sys.path.insert(0, 'config'); import custom_components.rf_remote; print('ok')"
```

## `radio_frequency` platform — what is surprising

Source: `../core/homeassistant/components/radio_frequency/__init__.py`.

- **`async_get_transmitters(hass, frequency, modulation)` is
  `@callback`-decorated → synchronous**, returns `list[str]`. The
  `async_` prefix is HA's "must run on the event loop" convention,
  not "is a coroutine". Awaiting it raises
  `TypeError: 'list' object can't be awaited`. (line 67)
- It raises `HomeAssistantError` for **two distinct cases**: component
  not loaded (`translation_key="component_not_loaded"`) AND no
  transmitter entities registered
  (`translation_key="no_transmitters"`). Both should be surfaced as
  "no transmitter available" to the user.
- The `radio_frequency` core component is **loaded on demand** by
  transmitter integrations (ESPHome, Sonoff, etc.) that hard-depend
  on it. `after_dependencies: ["radio_frequency"]` in our manifest
  only orders startup; it does **not** force-load. In config flows,
  explicitly call
  `await async_setup_component(self.hass, "radio_frequency", {})`
  before invoking the platform's API.
- **`async_send_command(hass, entity_id_or_uuid, command, context=None)`
  is genuinely async.** Param name is accurate: it accepts both
  entity_id strings and registry UUIDs. (line 104)
- A transmitter entity's `state` is the **ISO-8601 timestamp of its
  last sent command**, or `None` (rendered as `unknown`) if it has
  never transmitted. A fresh, working transmitter therefore reads as
  `STATE_UNKNOWN`. Do **not** treat that as unavailable. Compare
  against `STATE_UNAVAILABLE` only.
- `ModulationType.OOK` is the only modulation supported in 2026.5.

## `rf_protocols` package — what is available

Repo: <https://github.com/home-assistant-libs/rf-protocols>. Pulled in
transitively by `radio_frequency`; do **not** add it to
`manifest.json`'s `requirements`.

```python
from rf_protocols.commands import OOKCommand
OOKCommand(
    frequency: int,        # Hz, e.g. 433_920_000
    timings: list[int],    # alternating mark (+µs) / space (-µs)
    repeat_count: int = 0,
    symbol_rate: int | None = None,
    output_power: float | None = None,
)
```

Also available for future format support: `PT2262Command`,
`EV1527Command`, `KakuCommand`, `SomfyRTSCommand`.
`rf_protocols.codes.*` contains only pre-built device codes (Honeywell,
Novy, Somfy) — no generic builders.

Timings convention: alternating positive (mark µs) and negative
(space µs). Matches Flipper RAW. Same format produced by `rtl_433 -A`,
Tasmota `RfRaw`, and ESPHome's `remote_receiver dump: raw`.

## HA conventions used here

### Canonical references
- **Consumer of `radio_frequency`** → mirror
  `../core/homeassistant/components/honeywell_string_lights/`:
  - `entity.py` is the canonical transmitter-availability pattern
    (state subscription, `er.async_validate_entity_id` resolution,
    `STATE_UNAVAILABLE`-only check).
  - `light.py` is the canonical send-command pattern.
- **Options flow with menu (add/remove/edit list)** → see
  `../core/homeassistant/components/schedule/`.

### `strings.json` menu labels (gotcha)
`menu_options` for `async_show_menu(step_id="init", ...)` must be
nested at `options.step.init.menu_options.*`, **not** as a top-level
sibling of `step`. Wrong nesting renders rows with no labels.
See `../core/homeassistant/components/here_travel_time/strings.json:24-30`
and `../core/homeassistant/components/airos/strings.json:112`.

### `description_placeholders`
`async_show_form(..., description_placeholders={"x": "..."})`
substitutes `{x}` tokens in the matching step's `description` string
in `strings.json`.

### Storing a transmitter reference
`EntitySelector` returns an entity_id. To survive transmitter renames,
the canonical pattern stores whatever was returned and resolves it at
read time via
`er.async_validate_entity_id(er.async_get(hass), stored_ref)` — accepts
either entity_id or registry UUID, returns canonical entity_id (needed
because `hass.states.get(...)` only accepts entity_id, while
`async_send_command(...)` accepts either).

### Two-step config flow
First step's method must be `async_step_user`. Subsequent steps can
have any name and are reached by returning
`await self.async_step_<name>()`. The step's UI is keyed by `step_id`
in both `async_show_form(step_id=...)` and the `strings.json` `step`
block. Persist state on `self` between steps.

## HACS publishing

- `hacs.json` at repo root: `name`, `content_in_root: false`,
  `homeassistant: "<min version>"`, `render_readme: true`.
- `manifest.json` must have `codeowners`, `documentation`,
  `issue_tracker` — HACS Action enforces these even for custom-repo
  installs.
- HACS reads the version from **GitHub releases (tags)**, not from
  `manifest.json`. Tag and create a release for every version bump.
- CI validators are in `.github/workflows/validate.yaml`:
  `home-assistant/actions/hassfest@master` and `hacs/action@main`.

## Bug log (root causes, not just fixes)

| Symptom | Root cause | Fix landed in |
|---|---|---|
| "Needs HA 2026.5" abort despite 2026.5.1 being installed | `radio_frequency` core wasn't loaded at config-flow time; `async_get_transmitters` raised `HomeAssistantError`, which we surfaced as "platform missing" | Call `async_setup_component(hass, "radio_frequency", {})` first; treat error as "no transmitter" → `config_flow.py` |
| `TypeError: 'list' object can't be awaited` on submit | `async_get_transmitters` is `@callback`-decorated → sync, despite the `async_` prefix | Dropped the `await` → `config_flow.py` |
| Options-flow menu renders empty rows (just chevrons) | `menu_options` was at `options.menu_options` in strings.json; HA looks at `options.step.init.menu_options` | Re-nested inside the step block → `strings.json`, `translations/en.json` |
| Entities show **Unavailable** even with a healthy transmitter | Availability check excluded `STATE_UNKNOWN`; transmitter state is `unknown` until the first command is sent | Compare against `STATE_UNAVAILABLE` only → `entity.py` |

Every fix has a corresponding git commit with an explanatory message;
`git log --oneline custom_components/rf_remote/` is the authoritative
history.

## Project-specific conventions

- `entry.data` holds: `name`, `transmitter`, `frequency`.
- `entry.options` holds two lists: `buttons` and `switches`. Each
  button: `{id, name, frequency, timings, repeat_count}`. Each switch:
  `{id, name, on: {...}, off: {...}}` where the inner dicts have the
  same per-code shape as a button.
- Each command has its own `frequency` (defaulting to the device's) —
  supports a remote that emits on multiple bands. Rare but explicit.
- Switch is `_attr_assumed_state = True` + `RestoreEntity` (no feedback
  channel from RF).
- Device-registry identifier: `(DOMAIN, entry.entry_id)`. Entity
  unique_id: `f"{entry.entry_id}_{command_id}"` — surviving command
  renames.

## Out of scope (v1)

- Higher-level code formats (RC-Switch decimal+protocol+bits, PT2262
  tristate, EV1527 device+data, Pronto, Broadlink base64). The
  `rf_protocols.commands` constructors are ready; the integration
  needs a format selector in the options flow plus dispatch logic.
- RF receive / code learning.
- `cover` / `fan` / `light` entity domains.
- Editing existing commands (only add + remove for now).

## Where to look first when stuck

1. `../core/homeassistant/components/radio_frequency/__init__.py` for
   the platform's public API and the exact exceptions it raises.
2. `../core/homeassistant/components/honeywell_string_lights/` for the
   canonical consumer.
3. This repo's `git log` — every non-trivial fix has a commit message
   that explains the root cause.
