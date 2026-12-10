"""Reference-object photo measurement and approximate silhouette overlay.

This is the intake stage for an image-derived model. It does not guess scale. The operator gives a
known reference object (coin, A4 edge, ruler) and two pixel points on it; every measured dimension
then carries its own points, pixel distance, millimetre value, uncertainty and provenance.

The silhouette overlay is deliberately labelled approximate: it aligns a model's orthographic
outline to the measured object axis. It is a scale/likeness check, not a camera solve. A real
photogrammetry calibration would need the camera intrinsics and a planar target.

Usage:
    python -m intake.measure --photo part.jpg --spec measurement-spec.json --model part.stl

Spec:
{
  "reference": {"kind": "coin", "label": "US quarter", "known_mm": 24.26,
                "points": [[100, 200], [300, 200]]},
  "dimensions": [
    {"name": "outer_diameter", "points": [[400, 500], [800, 500]]}
  ],
  "operator_confirmed": false
}
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

try:
    from PIL import Image, ImageDraw
except Exception:  # pragma: no cover
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]

SUPPORTED_REFERENCES = {"coin", "a4", "ruler", "custom"}


class MeasurementError(ValueError):
    pass


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _point(value: Any, label: str) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise MeasurementError(f"{label} must be [x, y]")
    try:
        x, y = float(value[0]), float(value[1])
    except (TypeError, ValueError) as exc:
        raise MeasurementError(f"{label} must be numeric") from exc
    return x, y


def _distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def _validate_points(points: Any, size: tuple[int, int], label: str) -> tuple[tuple[float, float], tuple[float, float]]:
    if not isinstance(points, (list, tuple)) or len(points) != 2:
        raise MeasurementError(f"{label} needs exactly two points")
    a = _point(points[0], f"{label}[0]")
    b = _point(points[1], f"{label}[1]")
    w, h = size
    for name, p in (("a", a), ("b", b)):
        if not (0 <= p[0] <= w and 0 <= p[1] <= h):
            raise MeasurementError(f"{label}[{name}] is outside the photo ({w}×{h})")
    if _distance(a, b) < 1.0:
        raise MeasurementError(f"{label} points are too close; select a real reference length")
    return a, b


def _label(draw: Any, xy: tuple[float, float], text: str, fill: Any) -> None:
    x, y = xy
    draw.rectangle([x + 6, y - 16, x + 18 + len(text) * 7, y + 4], fill=(255, 255, 255))
    draw.text((x + 8, y - 14), text, fill=fill)


def _annotate(image: Any, reference: dict[str, Any], dims: list[dict[str, Any]]) -> Any:
    annotated = image.convert("RGB").copy()
    draw = ImageDraw.Draw(annotated)
    ref_a, ref_b = reference["_points"]
    draw.line([ref_a, ref_b], fill=(25, 90, 170), width=3)
    for p in (ref_a, ref_b):
        draw.ellipse([p[0] - 5, p[1] - 5, p[0] + 5, p[1] + 5], fill=(25, 90, 170))
    _label(draw, ref_b, f"{reference.get('label') or reference['kind']} {reference['known_mm']:g} mm", (25, 90, 170))
    for dim in dims:
        a, b = dim["_points"]
        draw.line([a, b], fill=(170, 50, 40), width=3)
        for p in (a, b):
            draw.ellipse([p[0] - 5, p[1] - 5, p[0] + 5, p[1] + 5], fill=(170, 50, 40))
        _label(draw, b, f"{dim['name']} {dim['mm']:.2f} mm", (170, 50, 40))
    return annotated


def _mesh_silhouette(model_path: Path, view: str = "auto") -> tuple[Any, tuple[float, float], str]:
    """Render a binary orthographic silhouette of a mesh with Pillow."""
    import numpy as np
    import trimesh

    loaded = trimesh.load(str(model_path), force="mesh")
    if isinstance(loaded, trimesh.Scene):
        loaded = loaded.to_mesh()
    verts = np.asarray(loaded.vertices, dtype=float)
    faces = np.asarray(loaded.faces, dtype=int)
    extents = verts.max(axis=0) - verts.min(axis=0)
    if view == "auto":
        axes = {"xy": (0, 1), "xz": (0, 2), "yz": (1, 2)}
        view = max(axes, key=lambda key: extents[axes[key][0]] * extents[axes[key][1]])
    axes = {"xy": (0, 1), "xz": (0, 2), "yz": (1, 2)}[view]
    a = verts[:, axes[0]]
    b = verts[:, axes[1]]
    amin, amax = float(a.min()), float(a.max())
    bmin, bmax = float(b.min()), float(b.max())
    width = max(1, int(round(amax - amin)))
    height = max(1, int(round(bmax - bmin)))
    mask = Image.new("L", (width + 4, height + 4), 0)
    draw = ImageDraw.Draw(mask)
    for f in faces:
        pts = [(a[i] - amin + 2, b[i] - bmin + 2) for i in f]
        draw.polygon(pts, fill=255)
    # Crop to the actual silhouette.
    bbox = mask.getbbox()
    if bbox:
        mask = mask.crop(bbox)
    return mask, (float(amax - amin), float(bmax - bmin)), view


def _overlay(image: Any, model_path: Path, dim: dict[str, Any], view: str) -> Any:
    mask, model_extents, used_view = _mesh_silhouette(model_path, view=view)
    photo = image.convert("RGBA")
    a, b = dim["_points"]
    dx, dy = b[0] - a[0], b[1] - a[1]
    target = math.hypot(dx, dy)
    if target < 1:
        raise MeasurementError("primary dimension has no pixel length for overlay")
    scale = target / max(1.0, max(mask.size))
    new_size = (max(1, int(mask.width * scale)), max(1, int(mask.height * scale)))
    mask = mask.resize(new_size, Image.Resampling.LANCZOS)
    angle = math.degrees(math.atan2(dy, dx))
    if abs(angle) > 1:
        mask = mask.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
    rgba = Image.new("RGBA", mask.size, (190, 65, 45, 0))
    rgba.putalpha(mask.point(lambda p: int(p * 0.38)))
    center = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    left = int(center[0] - rgba.width / 2)
    top = int(center[1] - rgba.height / 2)
    photo.alpha_composite(rgba, (left, top))
    draw = ImageDraw.Draw(photo)
    draw.text((8, 8), f"Approximate silhouette overlay ({used_view}); not camera-calibrated",
              fill=(120, 30, 20, 255))
    return photo.convert("RGB")


def measure(
    photo_path: str | Path,
    spec: dict[str, Any],
    *,
    model_path: str | Path | None = None,
    out_dir: str | Path | None = None,
    view: str = "auto",
    operator_confirmed: bool | None = None,
) -> dict[str, Any]:
    if Image is None:
        raise MeasurementError("Pillow is required; install it in the active environment")
    photo_path = Path(photo_path)
    if not photo_path.is_file():
        raise MeasurementError(f"photo does not exist: {photo_path}")
    image = Image.open(photo_path)
    size = image.size
    reference = spec.get("reference")
    if not isinstance(reference, dict):
        raise MeasurementError("spec.reference is required")
    kind = str(reference.get("kind", "")).lower()
    if kind not in SUPPORTED_REFERENCES:
        raise MeasurementError(f"reference.kind must be one of {sorted(SUPPORTED_REFERENCES)}")
    try:
        known_mm = float(reference["known_mm"])
    except (KeyError, TypeError, ValueError) as exc:
        raise MeasurementError("reference.known_mm is required and must be a number") from exc
    if known_mm <= 0:
        raise MeasurementError("reference.known_mm must be positive")
    ref_points = _validate_points(reference.get("points"), size, "reference.points")
    ref_px = _distance(*ref_points)
    scale_mm_per_px = known_mm / ref_px

    dimensions_spec = spec.get("dimensions")
    if not isinstance(dimensions_spec, list) or not dimensions_spec:
        raise MeasurementError("spec.dimensions must be a non-empty list")
    dimensions: list[dict[str, Any]] = []
    names: set[str] = set()
    for index, raw in enumerate(dimensions_spec):
        if not isinstance(raw, dict):
            raise MeasurementError(f"dimensions[{index}] must be an object")
        name = str(raw.get("name") or f"dimension_{index + 1}")
        if name in names:
            raise MeasurementError(f"duplicate dimension name: {name}")
        names.add(name)
        a, b = _validate_points(raw.get("points"), size, f"dimensions[{index}].points")
        pixel = _distance(a, b)
        mm = pixel * scale_mm_per_px
        dimensions.append({
            "name": name,
            "points": [[a[0], a[1]], [b[0], b[1]]],
            "pixel_distance": round(pixel, 4),
            "mm": round(mm, 4),
            "uncertainty_mm": round(scale_mm_per_px * 2.0, 4),
            "method": "two-point planar; no lens distortion correction",
            "source": {
                "photo_sha256": sha256_file(photo_path),
                "reference_kind": kind,
                "reference_label": reference.get("label"),
                "reference_known_mm": known_mm,
                "reference_points": [[ref_points[0][0], ref_points[0][1]],
                                     [ref_points[1][0], ref_points[1][1]]],
            },
            "_points": (a, b),
        })

    annotated = _annotate(image, {"kind": kind, "label": reference.get("label"),
                                  "known_mm": known_mm, "_points": ref_points}, dimensions)
    out_dir = Path(out_dir) if out_dir else photo_path.parent / f"{photo_path.stem}_measurement"
    out_dir.mkdir(parents=True, exist_ok=True)
    annotated_path = out_dir / "annotated.png"
    annotated.save(annotated_path)
    result: dict[str, Any] = {
        "schema": 1,
        "photo": {
            "path": str(photo_path.resolve()),
            "sha256": sha256_file(photo_path),
            "width": size[0], "height": size[1],
        },
        "reference": {
            "kind": kind,
            "label": reference.get("label"),
            "known_mm": known_mm,
            "points": [[ref_points[0][0], ref_points[0][1]],
                       [ref_points[1][0], ref_points[1][1]]],
            "pixel_distance": round(ref_px, 4),
        },
        "scale_mm_per_px": round(scale_mm_per_px, 6),
        "dimensions": [{k: v for k, v in d.items() if k != "_points"} for d in dimensions],
        "operator_confirmed": bool(spec.get("operator_confirmed", False)
                                   if operator_confirmed is None else operator_confirmed),
        "annotated": str(annotated_path.resolve()),
        "method": "reference-object two-point scale; planar, no camera calibration",
        "limitations": [
            "Assumes the measured dimension and the reference are in the same plane.",
            "Lens distortion is not corrected.",
            "The silhouette overlay is an approximate scale/likeness guide, not a camera solve.",
        ],
    }
    if model_path:
        primary = dimensions[0]
        overlay = _overlay(image, Path(model_path), primary, view)
        overlay_path = out_dir / "silhouette-overlay.png"
        overlay.save(overlay_path)
        result["silhouette_overlay"] = str(overlay_path.resolve())
        result["silhouette_overlay_view"] = view
        result["silhouette_note"] = "Approximate; not camera-calibrated"
    image.close()
    measurement_path = out_dir / "measurement.json"
    measurement_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    result["measurement_json"] = str(measurement_path.resolve())
    result["measurement_sha256"] = sha256_file(measurement_path)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photo", required=True, type=Path)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--model", type=Path, help="optional mesh for silhouette overlay")
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--view", choices=["auto", "xy", "xz", "yz"], default="auto")
    parser.add_argument("--confirm", action="store_true",
                        help="record operator confirmation in the measurement")
    args = parser.parse_args(argv)
    try:
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        result = measure(args.photo, spec, model_path=args.model, out_dir=args.out_dir,
                         view=args.view, operator_confirmed=True if args.confirm else None)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
