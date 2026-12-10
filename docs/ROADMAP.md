# Roadmap

## In this release

- **Elegoo Mars 5 Ultra only.** The printer ID is a hard constant; `mars5-run` rejects any other
  `--printer`, and the intake GUI displays it read-only.
- **Resin is configurable.** Every official Mars 5 Ultra row in the bundled Elegoo table is
  searchable. Named profiles can be added, selected and defaulted with `mars5-resin`; bottle lot,
  opened date, expiry and calibration state are recorded per profile.
- Offline mesh repair, plate fit, supports, slicing, UVtools validation, fix loop, review page,
  print-settings sheet, human sign-off and manual USB export.

## Roadmap

1. Other printer models (different build volumes, file formats and printer profiles).
2. Resin families or printer/resin combinations that require a profile format beyond the
   Encrust TOML used here.
3. More image-to-3D backends and a stable TRELLIS/TripoSR Space; Hunyuan3D 2.1 is implemented.
4. A geometry-driven recipe planner for layer height, support strategy and hollow/drain
   recommendations with recorded rationale.
5. Physical outcome feedback and per-batch calibration records.
6. Optional read-only printer status, then supervised transfer/start on an isolated LAN.
7. MCP server packaging for non-Hermes agents.

Nothing on the roadmap weakens the hard rule: no printer contact by default; no physical print is
claimed from an offline file validation.
