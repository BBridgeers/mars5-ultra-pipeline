# Per-job settings vs. per-resin constants

The workflow is **not** a system that invents a new exposure for every mesh. Exposure is a
material/printer property, not a geometry property. The current release separates the two.

| Setting | Changes per job? | Current behaviour |
|---|---|---|
| Orientation | **Yes** | Operator preference or Encrust auto-orient; recorded and reviewed |
| Support placement/profile | **Yes** | `auto` (recommended), `light`, `medium`, `heavy`; `auto` sizes supports from geometry/load |
| Islands, suction, no-ground contacts | **Yes** | Encrust checks; UVtools exact-artifact scan; operator gate if unresolved |
| Hollow / drains / wall thickness | **Yes, if hollow** | Operator choice; drainage review; not silently changed |
| Scale / plate fit | **Yes** | Authored mm or target longest side; hard fit gate |
| Layer height | **Can vary by job** | Currently from the selected resin profile (official table default 0.05 mm), not auto-adapted to geometry |
| Normal/bottom exposure | **No — per resin, batch, printer and layer height** | Candidate midpoint from the official table; **must be calibrated**; the workflow does not re-tune exposure per mesh |
| Bottom layers / rest / lift / retract | **No — per resin/printer profile** | From the profile; official-table gaps use the bench/printer defaults and are labelled candidate |
| Build volume / resolution / firmware | **No — printer constant** | Fixed to Elegoo Mars 5 Ultra in this release |

## What “per-job” actually means here

A job-specific **recipe** can change orientation, support strategy, hollow/drain decisions, scale,
and slice output. It does not get to invent a new material exposure because the object is larger,
heavier, or more detailed. Exposure changes with resin chemistry, pigment, batch, temperature,
layer height, and the printer's light engine — those are calibration variables, not geometry
variables.

Support **volume** is also not a free knob. The policy is:

> minimum support contact and smallest support footprint that still guarantees support adequacy.

`light` is a preference that validation may reject. `auto` is the recommended default because it
sizes each support by what it holds. Choosing `heavy` everywhere is not “more perfect”; it creates
more contact artifacts.

## What a future automatic recipe engine may add

1. Layer-height selection from minimum feature size/detail target, with the resin profile's
   allowed range and a time/quality tradeoff.
2. Support strategy from measured overhang area, cross-section, height and mass — always subject
   to validation and recorded rationale.
3. Hollow/drain recommendation from volume and trapped-volume analysis, with operator approval.
4. Calibration-aware exposure lookup per resin **batch**, from measured coupons; never from
   uninspected web values at job time.
5. Physical outcome feedback feeding back into the batch calibration record.

None of those are claimed as implemented today. The current release is explicit about the gap.

## Online resources

The bundled official Elegoo Mars 5 Ultra table is a versioned local data source used to populate
the resin selector and generate **candidate** profiles. The workflow does not scrape random
printer settings from the internet during a job: that would make a print non-reproducible and
would bypass the calibration gate. New sources should be curated, dated, and recorded in the resin
registry before they affect a job.
