# Calibration

Calibration is a physical process. The pipeline cannot certify an exposure from a datasheet.

## Procedure

1. Select the resin profile in `mars5-intake` or via `mars5-resin`.
2. Confirm the bottle lot, production/opened date, expiry, and whether the resin is expired.
3. Start from the official Elegoo Mars 5 Ultra range midpoint; the GUI generates a candidate
   profile.
4. Slice and print `calibration/mars5_calibration_coupon.scad` (or the exported STL). The coupon
   has 0.5 mm exposure fins and a slot.
5. Measure the result, record the chosen normal/bottom exposure, layer height, and coupon outcome
   in the resin registry (`mars5-resin add` metadata).
6. Mark the profile calibrated only after the physical result is accepted.
7. Keep the calibration sheet with the resin batch. Clear/water-washable and opaque resins do not
   share results blindly.

## What the workflow records

`print-settings.md` lists the profile values and flags uncalibrated candidates as
**UNKNOWN — confirm** where appropriate. The final `mars5-signoff` records the operator, exact
slice hash, settings hash, and any manual tweaks.

## Hard boundary

The official table gives ranges, not a guarantee. The model never silently tunes exposure per
mesh. Physical first-pass success also depends on machine condition, vat/film, temperature, resin
batch, supports, and operator execution.
