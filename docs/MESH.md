# Mesh inspection and repair

Offline stage between image-to-3D and Encrust. No printer, no network.

## Tool choice

- **trimesh 5.2.3** — loading, metrics, 3MF, thin-wall ray casting.
- **pymeshlab 2025.7.post1** — topology repair: duplicate vertices/faces, null faces,
  non-manifold edges/vertices, hole closing, coherent face orientation.
- **numpy 2.5.5, scipy 1.18.1, networkx 3.7** — trimesh graph operations.
- **lxml 6.2.1** — 3MF read/write.
- **rtree 1.4.1** — ray intersections for thickness.
- **manifold3d 4.0.0** — boolean operations for the calibration coupon.

**Why not trimesh's `repair.fill_holes` alone:** on a cube with one face removed it reports
watertight but produces the wrong volume (observed 5000 instead of 6000). It is not trusted as
the repair engine. Pymeshlab restores the correct 6000 on the same mesh and also repairs
non-manifold duplicates.

## Environment

The dependencies live in the installed package environment. For a checkout:

```sh
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python -m pip install .
```

## Inspect

```sh
python bench/mesh_check.py model.stl --json
```

Reports: SHA-256, faces/vertices, watertight, winding, volume, volume reliability, extents,
bounds, shells, boundary edges, hole loops, non-manifold edges, duplicate faces, degenerate
faces, source units and warnings.

## Repair and export

```sh
python bench/mesh_check.py model.glb \
  --out repaired.stl --scale-longest-mm 80 --thin-wall --job <job_id>
```

- Refuses to overwrite the source.
- Repairs topology and holes with pymeshlab.
- Inverts everywhere if the repaired volume is negative.
- Scales uniformly to the requested longest side in millimetres.
- Exports STL or 3MF; writes `<out>.report.json`.
- Exits 0 only when the repaired mesh is watertight, manifold, positively oriented and has
  positive volume. Otherwise exits 2 and marks `printable_candidate: false`.
- `--job` appends a `mesh-repair` event to the ledger; it does not advance job status.

## Verified results

- Test suite: **51**, including six mesh tests under the installed environment.
- Broken cube (one face removed): before watertight false, 4 boundary edges, 1 hole, volume
  4500; after watertight true, 0 boundary edges, volume 6000 at 1×, 48000 at 60 mm (2×).
- Inverted cube: repaired watertight, winding consistent, volume positive; the report records
  `inverted_after_repair: true`.
- Thin plate 0.5 mm: flagged by ray thickness; `operator_review_required: true`.
- Rook: 235,974 faces, watertight, 6 shells, volume 11,708; thin-wall p10 1.87 mm, no
  sub-0.8 mm samples. Six shells remain an operator-review item.
- Calibration coupon: 20 × 20 × 13 mm, 1,132 faces, watertight, 1 shell, SHA-256
  `2a22522179dfb5889104ec6748b3cfebd6a559005d7f5f34bb7baae43be0a069`. Generated from
  `calibration/mars5_calibration_coupon.scad` with OpenSCAD. The 7% thin-wall reading is
  intentional: the 0.5 mm fins and slot are the exposure test.

## Limitations

- Hole filling is topological; it does not reconstruct missing surface detail.
- Closing all holes can seal intentional drainage holes. Operator review is required before
  supports/slicing.
- Thin-wall values are an inward-ray estimate at the largest face centroids, not a guarantee.
- Multiple shells are preserved, not merged. Overlapping shells and self-intersections are not
  detected here.
- STL/OBJ are unitless. Without `--scale-longest-mm` or `--assume-mm`, millimetre thresholds are
  not applied.
- 3MF is written in millimetres by convention; verify the slicer's unit display.
- This stage does not prove a file prints. Encrust supports, UVtools, and a physical calibration
  print remain mandatory.

## Files

- `mars5/mesh.py` — inspection, thickness, repair.
- `bench/mesh_check.py` — CLI.
- `calibration/mars5_calibration_coupon.scad` — canonical parametric coupon.
- `calibration/mars5_calibration_coupon.stl` — OpenSCAD export.
- `bench/make_calibration_coupon.py` — trimesh fallback generator.
- `calibration/mars5_calibration_coupon_fallback.stl` — fallback export, if generated.
- `tests/test_mesh.py` — broken/inverted/thin/3MF tests.
- `requirements-mesh.txt` — pinned dependencies.
