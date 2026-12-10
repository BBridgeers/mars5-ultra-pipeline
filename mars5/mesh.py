"""Offline mesh inspection and repair for the Mars 5 Ultra pipeline.

This module never contacts a printer. It answers three questions:

1. Is this mesh physically sane (watertight, manifold, positive volume, known units)?
2. Can it be repaired, and did the repair actually preserve the geometry?
3. Is it thin-walled at the intended print size?

Inspection uses trimesh. Repair uses pymeshlab, because trimesh's own `fill_holes` can
report watertight while producing the wrong volume. The repaired result is re-inspected;
a repair that does not converge is a failure, not a warning.
"""

from __future__ import annotations

import importlib.metadata
import tempfile
import time
from pathlib import Path
from typing import Any

from .artifacts import sha256_file

try:
    import numpy as np
except Exception:  # pragma: no cover - exercised only on a broken install
    np = None  # type: ignore[assignment]

try:
    import trimesh
except Exception:  # pragma: no cover
    trimesh = None  # type: ignore[assignment]

try:
    import pymeshlab as pml
except Exception:  # pragma: no cover
    pml = None  # type: ignore[assignment]

MESH_SUFFIXES = {".stl", ".obj", ".ply", ".glb", ".gltf", ".3mf"}
OUTPUT_SUFFIXES = {".stl", ".3mf"}
REPAIR_FILTERS = (
    "meshing_remove_duplicate_vertices",
    "meshing_remove_duplicate_faces",
    "meshing_remove_null_faces",
    "meshing_repair_non_manifold_edges",
    "meshing_repair_non_manifold_vertices",
)
LIMITATIONS = (
    "Hole filling is topological: it seals boundaries, it does not reconstruct missing surface detail.",
    "Thin-wall values are an inward-ray estimate at the largest face centroids, not a guarantee.",
    "STL and OBJ are unitless. A scale must be supplied before any millimetre threshold is trusted.",
    "Multiple shells are preserved, not merged. Overlapping shells and self-intersections are not detected here.",
    "Closing holes can seal intentional openings such as drainage holes; the operator must review the result.",
)


class MeshToolError(RuntimeError):
    """A required mesh dependency or input is missing."""


def _version(package: str) -> str:
    try:
        return importlib.metadata.version(package)
    except Exception:
        return "unknown"


def _require(repair: bool = False, thin_wall: bool = False, three_mf: bool = False) -> None:
    if trimesh is None or np is None:
        raise MeshToolError(
            "trimesh and numpy are required. Use the installed package environment, or run: "
            "python -m pip install trimesh numpy scipy networkx"
        )
    if repair and pml is None:
        raise MeshToolError(
            "pymeshlab is required for repair. Run: python -m pip install pymeshlab"
        )
    if thin_wall:
        try:
            import rtree  # noqa: F401
        except Exception as exc:
            raise MeshToolError(
                "rtree is required for ray thickness. Run: python -m pip install rtree"
            ) from exc
    if three_mf:
        try:
            import lxml  # noqa: F401
        except Exception as exc:
            raise MeshToolError(
                "lxml is required for 3MF. Run: python -m pip install lxml"
            ) from exc


def _mesh_from_loaded(loaded: Any) -> Any:
    if isinstance(loaded, trimesh.Scene):
        loaded = loaded.to_mesh()
    if loaded is None or len(loaded.faces) == 0:
        raise MeshToolError("file contains no triangle mesh")
    loaded.merge_vertices()
    loaded.remove_unreferenced_vertices()
    return loaded


def load_mesh(path: str | Path) -> Any:
    """Load STL/OBJ/PLY/GLB/GLTF/3MF into one trimesh.Trimesh."""
    _require()
    path = Path(path)
    if not path.is_file():
        raise MeshToolError(f"input does not exist: {path}")
    if path.suffix.lower() not in MESH_SUFFIXES:
        raise MeshToolError(
            f"unsupported mesh type {path.suffix!r}; expected {sorted(MESH_SUFFIXES)}"
        )
    loaded = trimesh.load(str(path), process=True)
    return _mesh_from_loaded(loaded)


def _edge_data(mesh: Any) -> tuple[Any, Any]:
    if len(mesh.faces) == 0:
        return np.array([], dtype=int), np.array([], dtype=int)
    unique, counts = np.unique(mesh.edges_sorted, axis=0, return_counts=True)
    return unique, counts


def _hole_count(unique: Any, counts: Any) -> int | None:
    boundary = unique[counts == 1]
    if len(boundary) == 0:
        return 0
    try:
        import networkx as nx
    except Exception:
        return None
    graph = nx.Graph()
    graph.add_edges_from(map(tuple, boundary.tolist()))
    return len(list(nx.connected_components(graph)))


def _source_units(path: str | Path, assume_mm: bool) -> str:
    if assume_mm:
        return "mm (assumed by operator)"
    suffix = Path(path).suffix.lower()
    if suffix in {".glb", ".gltf"}:
        return "meters (glTF convention; verify)"
    if suffix == ".3mf":
        return "file units (3MF; usually mm)"
    return "unitless (STL/OBJ/PLY); scale required"


def inspect_mesh(mesh: Any, path: str | Path, assume_mm: bool = False) -> dict[str, Any]:
    """Measure a mesh without changing it."""
    _require()
    unique, counts = _edge_data(mesh)
    boundary_edges = int((counts == 1).sum()) if len(counts) else 0
    nonmanifold_edges = int((counts > 2).sum()) if len(counts) else 0
    holes = _hole_count(unique, counts)

    try:
        faces_sorted = np.sort(mesh.faces, axis=1)
        _, face_counts = np.unique(faces_sorted, axis=0, return_counts=True)
        duplicate_faces = int((face_counts - 1).sum())
    except Exception:
        duplicate_faces = 0

    try:
        degenerate_faces = int((~mesh.nondegenerate_faces()).sum())
    except Exception:
        degenerate_faces = 0

    try:
        body_count = int(mesh.body_count)
    except Exception:
        body_count = None

    watertight = bool(mesh.is_watertight)
    winding = bool(mesh.is_winding_consistent)
    try:
        is_volume = bool(mesh.is_volume)
    except Exception:
        is_volume = False
    try:
        volume = float(mesh.volume)
    except Exception:
        volume = 0.0
    try:
        area = float(mesh.area)
    except Exception:
        area = 0.0

    extents = [float(x) for x in mesh.extents]
    bounds = [[float(v) for v in row] for row in mesh.bounds] if mesh.bounds is not None else None
    source_units = _source_units(path, assume_mm)
    warnings: list[str] = []
    if not watertight:
        warnings.append("mesh is not watertight")
    if boundary_edges:
        warnings.append(f"{boundary_edges} boundary edges; {holes if holes is not None else 'unknown'} hole loop(s)")
    if nonmanifold_edges:
        warnings.append(f"{nonmanifold_edges} non-manifold edges")
    if duplicate_faces:
        warnings.append(f"{duplicate_faces} duplicate face(s)")
    if degenerate_faces:
        warnings.append(f"{degenerate_faces} degenerate face(s)")
    if not winding:
        warnings.append("face winding is inconsistent")
    if watertight and volume <= 0:
        warnings.append("closed mesh has non-positive volume; normals may be inward")
    if body_count is not None and body_count > 1:
        warnings.append(f"{body_count} shells; confirm they are intentional")
    if not assume_mm and Path(path).suffix.lower() in {".stl", ".obj", ".ply"}:
        warnings.append("source units are unitless; scale is required for millimetre checks")

    return {
        "path": str(Path(path).resolve()),
        "file_sha256": sha256_file(path),
        "file_bytes": Path(path).stat().st_size,
        "vertex_count": int(len(mesh.vertices)),
        "face_count": int(len(mesh.faces)),
        "watertight": watertight,
        "winding_consistent": winding,
        "is_volume": is_volume,
        "volume": volume,
        "volume_reliable": watertight and winding,
        "surface_area": area,
        "extents": extents,
        "bounds": bounds,
        "shells": body_count,
        "boundary_edges": boundary_edges,
        "holes": holes,
        "nonmanifold_edges": nonmanifold_edges,
        "duplicate_faces": duplicate_faces,
        "degenerate_faces": degenerate_faces,
        "source_units": source_units,
        "warnings": warnings,
        "printable_topology": bool(
            watertight and boundary_edges == 0 and nonmanifold_edges == 0
            and degenerate_faces == 0 and winding and volume > 0
        ),
    }


def estimate_thickness(mesh: Any, samples: int = 500, mm_units: bool = False) -> dict[str, Any]:
    """Estimate wall thickness by casting inward rays from the largest face centroids.

    This measures the distance to the first opposite surface, which is what a slicer cares
    about. It is not a full thickness field and it will miss cavities smaller than the sample.
    """
    _require(thin_wall=True)
    samples = max(12, min(int(samples), len(mesh.faces)))
    diagonal = float(np.linalg.norm(mesh.extents))
    epsilon = max(diagonal * 1e-4, 1e-9)
    centers = mesh.triangles_center
    normals = mesh.face_normals
    index = np.argsort(mesh.area_faces)[-samples:]
    origins = centers[index] - normals[index] * epsilon
    directions = -normals[index]
    started = time.time()
    locations, ray_index, _ = mesh.ray.intersects_location(
        origins, directions, multiple_hits=False
    )
    if len(locations) == 0:
        return {
            "samples": 0, "requested": samples, "seconds": round(time.time() - started, 2),
            "min": None, "p10": None, "median": None, "max": None,
            "threshold_applied": False, "thin_fraction": None,
            "method": "inward normal ray at largest-face centroids",
        }
    distances = np.linalg.norm(locations - origins[ray_index], axis=1)
    threshold_applied = bool(mm_units)
    return {
        "samples": int(len(distances)),
        "requested": samples,
        "seconds": round(time.time() - started, 2),
        "min": float(np.min(distances)),
        "p10": float(np.percentile(distances, 10)),
        "median": float(np.median(distances)),
        "max": float(np.max(distances)),
        "thin_fraction": float(np.mean(distances < 0.8)) if threshold_applied else None,
        "threshold_applied": threshold_applied,
        "threshold_mm": 0.8 if threshold_applied else None,
        "method": "inward normal ray at largest-face centroids",
    }


def repair_mesh(
    input_path: str | Path,
    output_path: str | Path,
    *,
    scale_longest_mm: float | None = None,
    thin_wall: bool = False,
    samples: int = 500,
    assume_mm: bool = False,
) -> dict[str, Any]:
    """Repair a mesh, export STL/3MF, and return a before/after evidence report."""
    input_path = Path(input_path)
    output_path = Path(output_path)
    if input_path.resolve() == output_path.resolve():
        raise MeshToolError("refusing to overwrite the source mesh")
    if output_path.suffix.lower() not in OUTPUT_SUFFIXES:
        raise MeshToolError(f"output must be one of {sorted(OUTPUT_SUFFIXES)}, got {output_path.suffix!r}")
    if scale_longest_mm is not None and scale_longest_mm <= 0:
        raise MeshToolError("--scale-longest-mm must be positive")
    _require(repair=True, thin_wall=thin_wall, three_mf=output_path.suffix.lower() == ".3mf")

    before_mesh = load_mesh(input_path)
    before = inspect_mesh(before_mesh, input_path, assume_mm=assume_mm)
    started = time.time()
    warnings: list[str] = []
    actions: list[str] = []
    failed_filters: list[str] = []

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_in = Path(temp_dir) / "input.stl"
        temp_out = Path(temp_dir) / "repaired.stl"
        before_mesh.export(temp_in)
        mesh_set = pml.MeshSet()
        mesh_set.load_new_mesh(str(temp_in))
        for name in REPAIR_FILTERS:
            try:
                mesh_set.apply_filter(name)
                actions.append(name)
            except Exception as exc:
                failed_filters.append(f"{name}: {exc}")
        try:
            mesh_set.apply_filter("meshing_close_holes", maxholesize=100000)
            actions.append("meshing_close_holes(maxholesize=100000)")
        except Exception as exc:
            failed_filters.append(f"meshing_close_holes: {exc}")
        try:
            mesh_set.apply_filter("meshing_re_orient_faces_coherently")
            actions.append("meshing_re_orient_faces_coherently")
        except Exception as exc:
            failed_filters.append(f"meshing_re_orient_faces_coherently: {exc}")
        mesh_set.save_current_mesh(str(temp_out))
        repaired = trimesh.load(str(temp_out), process=True)
        repaired = _mesh_from_loaded(repaired)

    inverted = False
    if repaired.volume < 0:
        repaired.invert()
        inverted = True
        actions.append("invert_faces_to_outward")

    scale_factor = None
    if scale_longest_mm is not None:
        longest = float(max(repaired.extents))
        if longest <= 0:
            raise MeshToolError("repaired mesh has zero extent")
        scale_factor = float(scale_longest_mm) / longest
        repaired.apply_scale(scale_factor)
        actions.append(f"scale_longest_mm({scale_longest_mm})")

    mm_units = bool(scale_factor is not None or assume_mm or before["source_units"].startswith("mm"))
    thickness = estimate_thickness(repaired, samples=samples, mm_units=mm_units) if thin_wall else None

    output_path.parent.mkdir(parents=True, exist_ok=True)
    repaired.export(str(output_path))
    after = inspect_mesh(repaired, output_path, assume_mm=mm_units)

    if failed_filters:
        warnings.extend(failed_filters)
    if inverted:
        warnings.append("normals were globally inward after repair; faces were inverted")
    shell_count = after["shells"] if after["shells"] is not None else before["shells"]
    if shell_count is not None and shell_count > 1:
        warnings.append(f"{shell_count} shells remain; confirm they are intentional")
    if thickness:
        if not thickness["threshold_applied"]:
            warnings.append("thin-wall values are in source units, not millimetres")
        elif thickness["thin_fraction"] and thickness["thin_fraction"] > 0.05:
            warnings.append(
                f"{thickness['thin_fraction']:.1%} of sampled surface is under 0.8 mm"
            )
    if before["volume_reliable"] and after["volume_reliable"] and before["volume"] > 0:
        change = abs(after["volume"] - before["volume"]) / before["volume"]
        if change > 0.5:
            warnings.append(f"volume changed {change:.1%} during repair; inspect before printing")

    topology_ok = bool(after["printable_topology"])
    status = "ok" if topology_ok else "failed"
    report = {
        "schema": 1,
        "status": status,
        "input": before,
        "output": after,
        "repair": {
            "tool": "pymeshlab",
            "tool_version": _version("pymeshlab"),
            "actions": actions,
            "failed_filters": failed_filters,
            "inverted_after_repair": inverted,
            "scale_factor": scale_factor,
            "target_longest_mm": scale_longest_mm,
            "seconds": round(time.time() - started, 2),
        },
        "thickness": thickness,
        "warnings": warnings,
        "printable_candidate": topology_ok,
        "operator_review_required": bool(
            after["shells"] is not None and after["shells"] > 1
            or thickness and thickness["threshold_applied"] and (thickness["thin_fraction"] or 0) > 0.05
        ),
        "tools": {
            "trimesh": _version("trimesh"),
            "numpy": _version("numpy"),
            "pymeshlab": _version("pymeshlab"),
            "lxml": _version("lxml") if output_path.suffix.lower() == ".3mf" else None,
            "rtree": _version("rtree") if thin_wall else None,
        },
        "limitations": list(LIMITATIONS),
    }
    return report
