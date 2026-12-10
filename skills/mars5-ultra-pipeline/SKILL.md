---
name: mars5-ultra-pipeline
description: Use when running the Elegoo Mars 5 Ultra offline resin pipeline.
---

# Mars 5 Ultra offline pipeline

Scope is **Elegoo Mars 5 Ultra only**. Other printer models and any resin/printer combination that
needs a different printer profile are roadmap work. Resin selection within the Mars 5 Ultra is
configurable now.

Nothing here authorizes unattended printer actuation.

## Quality invariant

> Maximise first-pass print success and surface quality by using the least support contact and
> smallest support footprint that still guarantees support adequacy, plate fit, safety, and a
> validated slice. Never trade structural adequacy or validation for fewer supports.

## Hard rules

1. **No printer contact by default.** Do not discover, upload, start, or flash unless the operator
   explicitly reopens printer access. Manual USB is the active path.
2. **No physical validation claim.** A validated file is not a printed part.
3. **Resin exposure is calibration, not geometry.** The official Elegoo table supplies candidate
   ranges; print and measure a coupon before production. Never silently change exposure per mesh.
4. **Human sign-off before USB.** `mars5-signoff` binds the operator, exact slice SHA-256 and
   settings SHA-256; `mars5-usb` refuses without it.
5. **Image scale is gated.** A GLB/GLTF from an image generator needs a confirmed reference-object
   measurement; never infer scale from one image.
6. **No secrets.** No API keys, WiFi credentials, printer filesystem contents, or tokens in the
   ledger, artifacts, logs, or this skill.
7. **Stop on ambiguity.** Scale, resin, orientation, hollowing, no-ground supports and cosmetic
   acceptance are operator decisions when the engine cannot resolve them safely.

## Commands

```sh
mars5-intake                  # local drag/drop intake + searchable official resin selector
mars5-resin list              # named resin profiles
mars5-resin use <name>        # switch default resin without editing code
mars5-resin add <name> --profile <toml> --brand Elegoo --type "..." --color "..."
mars5-run model.stl --object "..." --operator "<name>" --resin <name|toml> \
  --supports auto --max-attempts 3
mars5-review <job_id>         # review.html, handoff.md, print-settings.md
mars5-signoff --job <job_id> --operator "<name>" --ack
mars5-usb --job <job_id> --dest <USB path>
```

Use `--accept-unknown` with `mars5-signoff` only after checking the `UNKNOWN — confirm` fields in
`print-settings.md`.

## Per-job vs per-resin

Per job: orientation, support strategy/placement, islands/suction, hollow/drain, scale, slice.
Per resin/batch/printer: layer height, normal/bottom exposure, bottom layers, lift/retract, rest.
The latter come from the selected profile and require calibration. See `docs/SETTINGS.md`.

## Review and sign-off

`mars5-review` writes a self-contained rotatable `review.html`, `handoff.md`, and
`print-settings.md` listing every known field with its source. It must say **NOT PHYSICALLY
VALIDATED**. Read the sheet, record manual tweaks, then sign off.

## Slicer reference

Runtime is Encrust. Lychee, Chitubox and Elegoo Slicer are operator references/fallbacks; field
labels vary by version. See `docs/SLICERS.md`. Do not claim a Lychee/Chitubox value was validated
unless its exact output was re-scanned and hash-bound.
