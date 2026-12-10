# Slicer reference: Encrust, Lychee, Chitubox, Elegoo Slicer

The runtime slicer in this release is **Encrust**. Lychee, Chitubox and Elegoo Slicer are
operator-facing references and fallbacks. Their field labels and supported keys change between
versions, so the exact mapping must be confirmed against the installed version.

## Runtime vs. reference

| Layer | Used by pipeline | Purpose |
|---|---|---|
| Encrust TOML + `print-settings.md` | Yes | Actual slice, layer height, exposure, lift/retract, support strategy |
| Lychee | No (v0.1) | Human handoff / fallback slicing; SDCP transfer is documented by Lychee but WiFi is tabled here |
| Chitubox | No (v0.1) | Human handoff / reference; `.ctb.goo` path |
| Elegoo Slicer / SatelLite | No (v0.1) | Official profile reference and `.goo` handoff |

Do not claim that a value entered in Lychee was validated by this pipeline unless the exact output
file was re-scanned by UVtools and bound by its SHA-256.

## Field mapping table

Use this as a checklist; confirm the label in your installed version.

| Concept | Encrust key | Lychee screen / concept | Chitubox / Elegoo equivalent |
|---|---|---|---|
| Layer height | `layer_height_mm` | Resin → Layer height | Layer height |
| Normal exposure | `exposure_s` | Resin → Exposure time | Normal exposure |
| Bottom exposure | `bottom_exposure_s` | Resin → Bottom exposure | Bottom exposure |
| Bottom layers | `bottom_layers` | Resin → Bottom layers | Bottom layer count |
| Lift distance | `lift_distance_mm` | Resin → Lift distance | Lift distance |
| Lift speed | `lift_speed_mm_min` | Resin → Lift speed | Lift speed |
| Retract distance | `retract_distance_mm` | Resin → Retract distance | Retract distance |
| Retract speed | `retract_speed_mm_min` | Resin → Retract speed | Retract speed |
| Rest after retract | `waits.after_retract_s` | Resin → Rest time | Rest time / wait after retract |
| Support strategy | `--supports auto / light / medium / heavy` | Supports → Auto/Manual, density/contact | Supports → Auto/manual |
| Orientation | `--orient` / operator pose | Layout → Rotate/Move | Rotate/Move |

## Lychee specifically

The user uses Lychee. For an exact, version-specific mapping, capture:

1. **Resin settings** — layer height, exposure, bottom exposure/layers, lift/retract, rest.
2. **Supports** — auto/manual mode, contact shape/diameter, density, angle, raft/base.
3. **Slice/export** — output format, anti-alias, tolerance, printer selected (Mars 5 Ultra).
4. **Version/about screen** — so the mapping names the right UI.

Lychee is not invoked by `mars5-run` in v0.1. If you slice in Lychee, treat its output as an
external artifact: validate the exact file with UVtools and use `mars5-review`/`mars5-signoff`
only if it has a matching job and hash. WiFi transfer from Lychee remains tabled with the rest of
the printer-access work.
