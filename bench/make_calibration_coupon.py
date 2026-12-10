#!/usr/bin/env python3
"""Build a fallback Mars 5 Ultra calibration coupon with trimesh/manifold3d.

The canonical coupon source is `calibration/mars5_calibration_coupon.scad`, exported with
OpenSCAD. This script exists only for hosts without OpenSCAD and writes `*_fallback.stl`; it
does not overwrite the canonical coupon.

The coupon is deliberately simple: a 20 mm base, three through-holes, four vertical fins from
0.5 to 2.0 mm, a 0.5 mm slot and a 3 mm pin. It prints flat without supports. The fins and slot
are the exposure/resolution test; supports are a separate print.

Run with the installed package environment.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_ROOT))

import trimesh  # noqa: E402
from trimesh.creation import box, cylinder  # noqa: E402

OUT = AGENT_ROOT / "calibration" / "mars5_calibration_coupon_fallback.stl"
MANIFEST = AGENT_ROOT / "calibration" / "mars5_calibration_coupon_fallback.json"


def build() -> trimesh.Trimesh:
    base = box(extents=(20, 20, 5))
    base.apply_translation((0, 0, 2.5))

    holes = []
    for x, radius in ((-6.0, 2.5), (0.0, 1.0), (6.0, 0.5)):
        hole = cylinder(radius=radius, height=8, sections=64)
        hole.apply_translation((x, 7.0, 2.5))
        holes.append(hole)

    slot = box(extents=(0.5, 8, 6))
    slot.apply_translation((-8.5, 2.0, 2.5))

    coupon = trimesh.boolean.difference([base, slot, *holes], engine="manifold")

    add = []
    for x, width in ((-6.0, 0.5), (-2.0, 1.0), (2.0, 1.5), (6.0, 2.0)):
        fin = box(extents=(width, 12, 8))
        fin.apply_translation((x, -2.0, 9.0))
        add.append(fin)

    pin = cylinder(radius=1.5, height=6, sections=64)
    pin.apply_translation((8.0, -6.0, 7.9))
    add.append(pin)

    coupon = trimesh.boolean.union([coupon, *add], engine="manifold")
    coupon.merge_vertices()
    coupon.remove_unreferenced_vertices()
    return coupon


def main() -> int:
    coupon = build()
    if len(coupon.faces) == 0:
        raise SystemExit("coupon generation produced no faces")
    if not coupon.is_watertight:
        raise SystemExit("coupon is not watertight; refusing to write")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    coupon.export(OUT)
    digest = hashlib.sha256(OUT.read_bytes()).hexdigest()
    manifest = {
        "schema": 1,
        "name": "Mars 5 Ultra flat calibration coupon (trimesh fallback)",
        "purpose": "Exposure, resolution, hole clearance, thin-fin and dimensional check",
        "dimensions_mm": [round(float(v), 3) for v in coupon.extents],
        "volume_mm3": round(float(coupon.volume), 3),
        "faces": int(len(coupon.faces)),
        "vertices": int(len(coupon.vertices)),
        "watertight": bool(coupon.is_watertight),
        "file": OUT.name,
        "sha256": digest,
        "print": "flat on the plate, no supports, 0.05 mm layers, 0.5 s rest",
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
