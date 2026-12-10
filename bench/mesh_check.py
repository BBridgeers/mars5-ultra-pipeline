#!/usr/bin/env python3
"""Inspect or repair a mesh for the Mars 5 Ultra pipeline.

Inspect:
  python bench/mesh_check.py model.stl --json

Repair and export:
  python bench/mesh_check.py model.glb --out repaired.stl \
      --scale-longest-mm 80 --thin-wall --job <job_id>

Use the installed environment or a checkout environment. trimesh is required; pymeshlab
is required for repair; rtree is required for thin-wall rays. No printer is contacted.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_ROOT))

from mars5.ledger import Mars5Ledger  # noqa: E402
from mars5.paths import default_db  # noqa: E402
from mars5.mesh import (  # noqa: E402
    MeshToolError, estimate_thickness, inspect_mesh, load_mesh, repair_mesh,
)


def _summary(result: dict) -> str:
    before = result.get("input") or result
    lines = [
        f"status: {result.get('status', 'inspected')}",
        f"file: {before.get('path')}",
        f"faces: {before.get('face_count')}  vertices: {before.get('vertex_count')}",
        f"watertight: {before.get('watertight')}  winding: {before.get('winding_consistent')}  "
        f"volume: {before.get('volume'):.4f}",
        f"boundary edges: {before.get('boundary_edges')}  holes: {before.get('holes')}  "
        f"non-manifold: {before.get('nonmanifold_edges')}  shells: {before.get('shells')}",
        f"extents: {before.get('extents')}  units: {before.get('source_units')}",
    ]
    after = result.get("output")
    if after:
        lines.extend([
            f"repaired: watertight={after.get('watertight')} volume={after.get('volume'):.4f} "
            f"boundary={after.get('boundary_edges')} non-manifold={after.get('nonmanifold_edges')}",
            f"repaired extents: {after.get('extents')}",
        ])
    for warning in result.get("warnings", []):
        lines.append(f"warning: {warning}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="STL, OBJ, PLY, GLB, GLTF or 3MF")
    parser.add_argument("--out", help="repaired STL or 3MF; omit for inspection only")
    parser.add_argument("--report", help="JSON report path (default: <out>.report.json)")
    parser.add_argument("--scale-longest-mm", type=float, help="uniformly scale the repaired mesh")
    parser.add_argument("--thin-wall", action="store_true", help="estimate wall thickness")
    parser.add_argument("--samples", type=int, default=500, help="rays for thin-wall estimate")
    parser.add_argument("--assume-mm", action="store_true", help="treat unitless input as millimetres")
    parser.add_argument("--job", help="optional ledger job to append a mesh-repair event")
    parser.add_argument("--db", default=str(default_db()))
    parser.add_argument("--json", action="store_true", help="print the full JSON report")
    args = parser.parse_args()

    try:
        if args.out:
            result = repair_mesh(
                args.input,
                args.out,
                scale_longest_mm=args.scale_longest_mm,
                thin_wall=args.thin_wall,
                samples=args.samples,
                assume_mm=args.assume_mm,
            )
        else:
            mesh = load_mesh(args.input)
            result = inspect_mesh(mesh, args.input, assume_mm=args.assume_mm)
            if args.thin_wall:
                result["thickness"] = estimate_thickness(
                    mesh, samples=args.samples, mm_units=args.assume_mm
                )
                thin_fraction = result["thickness"].get("thin_fraction")
                if result["thickness"].get("threshold_applied") and (thin_fraction or 0) > 0.05:
                    result.setdefault("warnings", []).append(
                        f"{thin_fraction:.1%} of sampled surface is under 0.8 mm"
                    )
                    result["operator_review_required"] = True
    except (MeshToolError, ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    report_path = None
    if args.out:
        report_path = Path(args.report) if args.report else Path(args.out).with_suffix(".report.json")
        report_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    elif args.report:
        report_path = Path(args.report)
        report_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    if args.job:
        ledger = Mars5Ledger(args.db)
        ledger.add_event(
            args.job,
            "mesh-repair" if args.out else "mesh-inspect",
            "verified" if result.get("status", "inspected") == "ok" else "failed",
            tool="pymeshlab" if args.out else "trimesh",
            tool_version=result.get("tools", {}).get("pymeshlab" if args.out else "trimesh"),
            input_sha256=result.get("input", result).get("file_sha256"),
            output_sha256=result.get("output", {}).get("file_sha256") if args.out else None,
            note=(f"status={result.get('status')}; warnings={len(result.get('warnings', []))}; "
                  f"report={report_path}"),
        )
        ledger.close()

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(_summary(result))
        if report_path:
            print(f"report: {report_path}")

    if args.out:
        return 0 if result.get("status") == "ok" else 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
