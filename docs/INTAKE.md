# Intake fields and final human sign-off

The GUI is a local intake form, not a print button. It saves the source, a complete job request,
a candidate resin profile and the exact runner command.

## Present in the intake GUI

| Field | Why it matters |
|---|---|
| Source file | Drag/drop any supported image, mesh or slice; extension selects the starting stage |
| Operator | Accountability and handoff ownership |
| Object name / intended use | Cosmetic, fit-critical and load requirements change support/orientation decisions |
| Copies | Production quantity |
| Orientation preference | Auto, flat, upright or operator review |
| Scale mode / target longest side | Authored millimetres or an explicit target; never inferred for a unitless mesh |
| Units acknowledgement | STL/OBJ are unitless |
| Solid / hollow / wall mm / drains | Hollowing is a design decision with drainage risk |
| Support strategy | Auto (recommended), light, medium or heavy; a preference, not a guarantee |
| Reference object / known length | Image scale gate |
| Image-to-3D backend / cloud consent | No image upload without per-job consent |
| Output | Manual USB only in this release |
| Priority | Surface quality vs time, still subject to validation |
| Resin search + official row | Candidate profile from the official Mars 5 Ultra table |
| Bottle lot / opened / expiry | Resin is batch- and date-sensitive |
| Calibration state | Candidate vs calibrated is a real gate |
| Physical-validation acknowledgement | A validated file is not a physical print |
| Notes | Cosmetic faces, no-support zones, fragile features, acceptance criteria |

## Missing from the first GUI pass — add before producing a real sign-off

- **Printer firmware version** (Mars 5 Ultra V1.5.1B has a capacitor-board caveat; never flash
  automatically).
- **Vat/film condition and resin temperature**; these affect exposure and peel behaviour.
- **Model provenance/licence** for AI-generated or downloaded meshes.
- **Cosmetic surfaces / no-support zones** as explicit geometry selections, not just prose notes.
- **Post-processing**: support removal, washing, curing, sanding, assembly.
- **Dimensional acceptance criteria** and who accepts the physical result.
- **Chitubox/Elegoo Slicer equivalent fields**, clearly separated from the Encrust runtime fields.
- **Image reference-point picker** inside the GUI; today the two-point measurement is a separate
  `mars5-measure` step.

## Exact settings sheet

After slicing, `mars5-review <job>` writes:

- `print-settings.md` — every known field with suggested value and source;
- `print-settings.json` — same data for tooling;
- `handoff.md` / `review.html` — operator review and evidence.

`UNKNOWN — confirm` is intentional. A value the job does not know is never invented.

## Final human gate

Manual USB export now requires:

```sh
mars5-signoff --job <job_id> --operator "<name>" --ack
```

If the settings sheet has unknowns:

```sh
mars5-signoff --job <job_id> --operator "<name>" --ack --accept-unknown
```

The signoff binds the operator, exact slice SHA-256 and settings SHA-256. `mars5-usb` refuses to
export without a matching signoff. The operator can still tweak settings in the slicer before
printing; those tweaks belong in the signoff notes and must not be represented as validated by the
pipeline.

The printer is never contacted by this gate. The operator starts the print on the touchscreen.
