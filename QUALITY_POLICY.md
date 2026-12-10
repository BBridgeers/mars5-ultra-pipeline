# Quality policy — first-pass, minimum-artifact

**This is the primary objective for every job, regardless of input.**

> **Maximize first-pass print success and surface quality by using the least support contact and
> smallest support footprint that still guarantees support adequacy, plate fit, safety, and a
> validated slice. Never trade structural adequacy or validation for fewer supports.**

Structural adequacy, plate fit, safety rules and exact-artifact validation are hard constraints.
Support minimisation is the optimisation objective inside those constraints.

## What is automatic

- The printer is fixed to the **Elegoo Mars 5 Ultra** in this release.
- The selected resin's candidate profile supplies layer height, normal/bottom exposure, bottom
  layers, rest time, and lift/retract values where the profile defines them.
- Orientation and support placement are proposed automatically by Encrust.
- UVtools validates islands, suction cups and other exact-artifact findings.
- The closed loop retries only safe automatic fixes, with a fresh slice hash and ledger event.
- Support strategies: `auto` (engine-sized, recommended), `light`, `medium`, `heavy`.

## What is not automatic

- Resin exposure is **not calibrated by the model**. The official Elegoo table is a starting
  range; a physical coupon is required.
- A support strategy is a preference, not a guarantee. `light` may be rejected by validation.
- Scale, measurement, orientation, no-ground supports, thin walls, suction and shell decisions
  are operator gates when the engine cannot resolve them safely.
- A validated file is **not a physical print result**. First-pass physical success still depends
  on machine condition, resin batch, temperature, calibration and operator execution.

## Why “flawless” is not the literal specification

“Flawless” is not measurable and cannot be guaranteed from geometry alone. The measurable
version is:

1. no unsupported islands;
2. no avoidable suction cups or trapped resin;
3. no avoidable support contact on cosmetic surfaces;
4. no avoidable thin-wall or fit failure;
5. exact-slice UVtools result accepted;
6. minimum support artifact consistent with 1–5.

That is the policy the workflow can enforce and record. Physical perfection remains the goal,
not a claim.
