# RF Remote

A Home Assistant integration that lets you turn captured RF codes into
**button** and **switch** entities, sent through any transmitter that
implements the [`radio_frequency`](https://www.home-assistant.io/integrations/radio_frequency/)
entity platform introduced in Home Assistant 2026.5 (Sonoff RF Bridge,
Broadlink, ESPHome, etc.).

It fills the gap between the new platform — which on its own only ships
device-specific integrations like `honeywell_string_lights` — and the
common need to drive arbitrary 433/315 MHz remotes (garage doors,
ceiling fans, cheap RF outlets) from automations.

## Requirements

- Home Assistant **2026.5** or later
- At least one configured `radio_frequency` transmitter entity
- HACS (recommended) or manual install access to `config/custom_components`

## Installation

### Via HACS (recommended)

1. In Home Assistant, open **HACS → ⋮ → Custom repositories**.
2. Add `https://github.com/howyoung-dev/ha-rf` with category **Integration**.
3. Click **Download** on the "RF Remote" entry, then restart Home Assistant.
4. Go to **Settings → Devices & services → Add integration**, search for
   **RF Remote**, and follow the prompts.

### Manual install

1. Copy the `custom_components/rf_remote/` directory into your Home
   Assistant `config/custom_components/` directory.
2. Restart Home Assistant.
3. Add the integration from **Settings → Devices & services**.

## Configuration

### Step 1 — add an RF device

Choose a name for the device (e.g. *Garage door remote*) and pick the
`radio_frequency` transmitter to send through. Only OOK-capable
transmitters that support 433.92 MHz are listed.

### Step 2 — add buttons and switches

Open the entry's **Configure** menu and choose:

- **Add a button** — a one-shot `button` entity that sends a single code
  on each press. Useful for doorbells, garage door triggers, scene
  remotes, etc.
- **Add a switch** — a `switch` entity that sends one code on
  *turn on* and a different code on *turn off*. Useful for RF outlets
  and lamps with paired remotes.

Each command takes:

| Field | Notes |
| --- | --- |
| Name | Becomes the entity name |
| Frequency (Hz) | Defaults to `433920000` |
| Timings | Pulse list in microseconds — positive for mark, negative for space |
| Repeat count | Number of additional re-transmissions (default 3) |

### Timings format

Timings are a list of alternating positive (RF on) and negative (RF off)
microsecond durations, matching `rf_protocols.commands.OOKCommand`:

```text
350, -1050, 350, -1050, 1050, -350, 350, -1050, ...
```

JSON arrays are accepted too:

```json
[350, -1050, 350, -1050, 1050, -350, 350, -1050]
```

### Capturing codes

Any of these will produce a timing list you can paste in:

- **`rtl_433`** with `-A` (analyze mode) prints raw pulse trains.
- **Sonoff RF Bridge** in learn mode can be decoded with
  [`rfraw-decode`](https://github.com/dahanc/rfraw) or by enabling Tasmota's
  `RfRaw` mode.
- **ESPHome** `remote_receiver:` with `dump: raw` writes timing arrays to
  the log.
- **Broadlink RM**'s learn mode can be converted with community tools.

## Limitations (v1)

- Transmit only. Receive / learn is out of scope.
- Raw OOK timing input only — higher-level protocols (RC-Switch decimal,
  PT2262, EV1527, Pronto, Broadlink base64) will land in a later release.
- Renaming the underlying transmitter entity unlinks the device; re-add
  the integration if you do.
- OOK modulation only (matches the Home Assistant 2026.5 platform).

## License

MIT — see [LICENSE](LICENSE).
