# Resin profiles and switching

Resin is deliberately **not** hard-coded. The Mars 5 Ultra is fixed; the material is selected per
job.

## The registry

`mars5-resin` stores named profiles under:

```text
<MARS5_HOME>/config.json
<MARS5_HOME>/profiles/resins/<name>.toml
```

`MARS5_HOME` is `~/.mars5` on macOS/Linux and `%LOCALAPPDATA%\mars5` on Windows. The bundled
bench profile is `bench-rock` and is clearly marked **candidate, not calibrated**.

```sh
mars5-resin init
mars5-resin list
mars5-resin show clear-green
mars5-resin use clear-green
mars5-resin add clear-green ./clear-green.toml \
  --label "Elegoo Water Washable 2.0 Clear Green" \
  --brand Elegoo --type "Water Washable 2.0" --color "Clear Green" \
  --lot "LOT-123" --opened 2026-01-01 --expiry 2027-08-26 --default
```

Then:

```sh
mars5-run model.stl --object "Part" --resin clear-green
# or an explicit path:
mars5-run model.stl --object "Part" --resin ./profiles/clear-green.toml
```

The runner records the resin name, profile path, profile SHA-256, bottle metadata and calibration
state in the job intent and print-settings sheet.

## GUI selection

`mars5-intake` loads the official Elegoo Mars 5 Ultra table (139 rows). Search by type, colour or
keyword; selecting a row generates a **candidate** profile from the published exposure ranges.
The GUI also records bottle lot, opened date, expiry and calibration state. It does not claim the
candidate is calibrated.

## Calibration rule

A profile is not production-ready because it exists. Print the calibration coupon, measure the
result, then update the profile and mark the registry entry calibrated. The policy and the
review/sign-off sheet explicitly flag uncalibrated candidates.

## Scope

This release supports the Mars 5 Ultra and any resin profile expressed in its Encrust TOML shape.
Other printer models, and resin/printer combinations that need a different profile format, are on
the roadmap. See [`ROADMAP.md`](ROADMAP.md).
