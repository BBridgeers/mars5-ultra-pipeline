# Intake fields and final human sign-off

The GUI is a local intake and run console. It saves the source, a complete job request,
a candidate resin profile, the browser-measured scale, and can launch the pipeline in a background
worker. The printer is never contacted.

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
| Reference object / known length + two-point canvas | Image scale gate |
| Image-to-3D backend / cloud consent | No image upload without per-job consent |
| Output | Manual USB only in this release |
| Priority | Surface quality vs time, still subject to validation |
| Resin search + official row | Candidate profile from the official Mars 5 Ultra table |
| Bottle lot / opened / expiry | Resin is batch- and date-sensitive |
| Calibration state | Candidate vs calibrated is a real gate |
| Physical-validation acknowledgement | A validated file is not a physical print |
| Notes | Cosmetic faces, no-support zones, fragile features, acceptance criteria |

## What is still missing from the first GUI pass

- **Firmware version / vat-firmware conditions** are recorded only when the user enters them; no
  automatic lookup.
- **Vat/film condition and resin temperature** are not prompted yet; temperature is recorded only
  via the CLI.
- **Model provenance/licence** for AI-generated or downloaded meshes.
- **Cosmetic surfaces / no-support zones** as explicit geometry selections, not just prose notes.
- **Post-processing**: support removal, washing, curing, sanding, assembly.
- **Dimensional acceptance criteria** and who accepts the physical result.
- **Chitubox/Elegoo/Lychee equivalent fields**, clearly separated from the Encrust runtime fields.
- **Real physical calibration and first print** — not software.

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
