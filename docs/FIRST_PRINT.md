# First physical print

This is the only part the offline pipeline cannot do for you. Use it when the printer is
physically available and the operator has approved the job.

## Before leaving the computer

1. Run `mars5-doctor`; every required check must read `OK`. Fix the reported item and rerun.
2. Slice the calibration coupon first:
   `calibration/mars5_calibration_coupon.stl` through `mars5-intake` or `mars5-run`.
3. Confirm the resin row, bottle lot, expiry and calibration state in the intake.
4. Review the rotatable page and `print-settings.md`. Every `UNKNOWN — confirm` must be checked
   against the actual machine, not guessed.
5. Sign off by operator name. `mars5-usb` refuses without a matching sign-off and slice hash.
6. Export to a clean USB stick. The manifest and `.goo` are written together.

## At the printer

1. Confirm the printer is the **Mars 5 Ultra** and the installed firmware/board match the
   settings sheet. Do not flash firmware as part of a print.
2. Check vat film, resin level, temperature and build plate cleanliness.
3. Insert the USB, select the exported `.goo` on the touchscreen, and verify the file name,
   layer count and estimated time against `print-settings.md`.
4. Start the print from the touchscreen. The pipeline does not start it.
5. Record the physical outcome: success, failure class, exposure/coupon result and any manual
   tweaks. Mark the resin profile calibrated only after the result is accepted.

## Calibration coupon

The coupon has 0.5 mm exposure fins and a slot. Start at the official Elegoo Mars 5 Ultra range
midpoint for the selected resin; change one variable at a time. A datasheet range is not a
guarantee, and a validated file is not a printed part.

## Do not

- Do not run a job with `MARS5_HOME` pointing at another user's data.
- Do not copy an unsigned `.goo` by hand; use `mars5-usb` so the hash and manifest are recorded.
- Do not start a print from a WiFi/SDCP path in this release; manual USB is the active path.
