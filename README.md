# Mars 5 Ultra pipeline

**A Mars 5 Ultra-only, offline-first resin print pipeline.** Drop in an image, a mesh, or an
existing slice; the pipeline handles scale gates, mesh repair, plate fit, orientation, supports,
slicing, independent UVtools validation, a rotatable review page, and a manual-USB handoff.

> **Supported printer:** Elegoo Mars 5 Ultra only. Other printer models, and any resin behaviour
> that needs a different printer profile, are on the roadmap. **Within the Mars 5 Ultra, resin
> type is configurable now:** the GUI has a searchable official 139-row selector, and
> `mars5-resin` stores named profiles and bottle metadata for switching without code changes.
>
> **No physical validation is claimed by an offline file check.** A validated file is not a
> printed part.
>
> **License:** Apache License 2.0 — see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).

**The printer is never contacted by the default workflow.** Output is a validated file and a
manifest for manual USB transfer; the operator starts the print on the touchscreen.

## The hard quality goal

> **Maximise first-pass print success and surface quality by using the least support contact and
> smallest support footprint that still guarantees support adequacy, plate fit, safety, and a
> validated slice. Never trade structural adequacy or validation for fewer supports.**

This is the primary objective for every job. See [`QUALITY_POLICY.md`](QUALITY_POLICY.md) for
what the workflow can automate and what still requires calibration and operator judgment.

## What it does

```
image ──→ image-to-3D (external/consented) ──→ reference measurement
mesh  ───────────────────────────────────────→ mesh repair / scale
sliced ──────────────────────────────────────→ review / handoff (current release: not re-queued)
                                              │
                                              ├─ plate-fit gate
                                              ├─ orientation + support strategy
                                              ├─ Encrust slice
                                              ├─ UVtools exact-artifact validation
                                              ├─ structured fix loop (max 3 attempts)
                                              ├─ rotatable review + handoff.md/json
                                              └─ validated .goo → manual USB
```

The closed-loop runner uses **fresh slice hashes** and ledger events for every attempt. It never
issues or consumes a transfer/start approval, and it never contacts a printer.

## Install

The public repository includes one-line installers for macOS/Linux and Windows. The installer is
per-user, no sudo/admin:

```sh
# macOS / Linux
curl -fsSL https://raw.githubusercontent.com/BBridgeers/mars5-ultra-pipeline/main/install.sh | bash
```

```powershell
# Windows PowerShell
irm https://raw.githubusercontent.com/BBridgeers/mars5-ultra-pipeline/main/install.ps1 | iex
```

The installer is per-user, no sudo/admin:

- Python 3.11+ virtual environment;
- pinned Encrust 0.9.0 and UVtools 7.2.0 with SHA-256 verification;
- profile and config directories under `MARS5_HOME` (default `~/.mars5` on macOS/Linux,
  `%LOCALAPPDATA%\mars5` on Windows);
- optional Hermes skill install if `hermes` is on PATH.

See [`INSTALL.md`](INSTALL.md) for manual installation and platform notes.

## Quick start

```sh
# 1. Open the local intake GUI
mars5-intake
```

Drag in a file, search the 139 official Elegoo Mars 5 Ultra resin rows, enter the bottle and
scale fields, and press **Save intake package** then **Run pipeline**. The GUI calls the free
image adapter when needed, runs the mesh/slice/UVtools sequence, and exposes sign-off and USB
controls. The CLI path remains available for headless use. Before the first physical run, use
[`docs/FIRST_PRINT.md`](docs/FIRST_PRINT.md); a validated file is not a printed part.

Or use the CLI directly:

```sh
mars5-resin list
mars5-resin add clear-green ./profiles/clear-green.toml \
  --label "Elegoo Water Washable 2.0 Clear Green" \
  --brand Elegoo --type "Water Washable 2.0" --color "Clear Green" \
  --lot LOT-123 --expiry 2027-08-26 --default

mars5-run model.stl \
  --object "Rodin star jig" --operator Blake \
  --resin clear-green --scale-longest-mm 150 --supports auto
```

Then:

```sh
mars5-review <job_id>
mars5-signoff --job <job_id> --operator "<name>" --ack
mars5-usb --job <job_id> --dest /path/to/USB
```

`mars5-signoff` is the final human gate. It binds the operator, the exact slice SHA-256 and the
settings SHA-256; `mars5-usb` refuses to export without it. Read `print-settings.md` first and
record any manual tweaks.

`--supports` values are `auto` (recommended), `light`, `medium`, and `heavy`. `auto` lets the
slicer size supports by geometry and load. A non-auto strategy is a preference: the runner stops
for an operator decision if the validation fails rather than silently changing it.

## Resin is configurable

The printer is fixed; resin is not. `mars5-resin` manages named profiles and bottle metadata:

```sh
mars5-resin list
mars5-resin show clear-green
mars5-resin use clear-green
mars5-resin add <name> --profile <toml> --label "..." --brand Elegoo \
  --type "..." --color "..." --lot "..." --opened 2026-01-01 --expiry 2027-01-01
```

Profiles live under `MARS5_HOME/profiles/resins/`; the registry is `MARS5_HOME/config.json`.
Selecting an official Elegoo row in the GUI generates a **candidate** TOML from the published
ranges. Calibrate it on the printer before production. See [`docs/RESIN.md`](docs/RESIN.md),
[`docs/SETTINGS.md`](docs/SETTINGS.md), [`docs/CALIBRATION.md`](docs/CALIBRATION.md) and
[`docs/SLICERS.md`](docs/SLICERS.md) for the resin procedure and the
Lychee/Chitubox/Elegoo field reference.

## Image-to-3D without a Meshy API key

```sh
mars5-image --image part.png --backend hunyuan --consent --out out/
```

The pipeline has a real `mars5-image` adapter for free/consented cloud generation. See
[`docs/FREE_IMAGE_TO_3D.md`](docs/FREE_IMAGE_TO_3D.md). Hunyuan3D 2.1 shape-only is the
default free route; TRELLIS and TripoSR are fallbacks when their Spaces are healthy; Meshy Free
stays manual. All image-derived meshes still go through repair, scale, supports and UVtools.


## Safety

- No discovery, upload, start, or firmware action in the default workflow.
- Manual USB is the only execution path in this release.
- Printer HTTP/SDCP services are treated as unauthenticated; isolate the printer LAN if WiFi is
  ever reopened.
- No credentials, WiFi passwords, printer filesystem contents, or API keys in the repository,
  ledger, artifacts or logs.
- A validated file is **not** a physical print result.

See [`SECURITY.md`](SECURITY.md).

## Repository layout

```
mars5/          ledger, approvals, artifacts, mesh, resin registry, fixes, review, GUI, policy
bench/          mesh_check, run_job, review, export_usb
intake/         reference-photo measurement and silhouette overlay
adapters/       optional read-only SDCP adapter (not used by default)
skills/         Hermes skill
profiles/       bundled bench-only resin profile
calibration/    OpenSCAD calibration coupon and manifest
tests/          unit tests
docs/           workflow, intake, resin, free image-to-3D, roadmap
.github/        CI matrix
```

## Tests

```sh
python -m unittest discover -s tests -v
```

The suite covers ledger/approvals, mesh repair, fix classification, reference measurement,
review/handoff, resin registry, measurement gate, and the optional read-only adapter. No test
contacts a printer or downloads a tool.

## Research archive

The separate private research repository holds the full source survey, official manuals, archived
third-party source trees and evidence ledger. It is deliberately **not** included here; this repo
contains only the shareable runtime, docs, tests and derived data.
