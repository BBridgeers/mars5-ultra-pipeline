# Examples

- `measurement-spec.example.json` — sample two-point reference spec for `mars5-measure`.
  Replace the pixel coordinates with points from your own photo and confirm the known reference
  length. The example values are illustrative, not a measurement of your object.
- `../calibration/mars5_calibration_coupon.scad` — parametric coupon source.
- `../calibration/mars5_calibration_coupon.stl` — exported coupon; verify its SHA-256 against
  `mars5_calibration_coupon.json`.

A local test cube can be generated without any external asset:

```sh
python - <<'PY'
import trimesh
trimesh.creation.box(extents=(20, 20, 20)).export("cube.stl")
PY
```
