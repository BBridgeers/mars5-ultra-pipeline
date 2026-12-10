#!/usr/bin/env python3
"""Closed-loop offline job runner for the Mars 5 Ultra pipeline.

Stages:
  source -> mesh repair/scale -> plate fit -> slice/supports -> UVtools -> classify -> retry/stop

The runner is offline by design. It never discovers, uploads to, or starts a printer, and it
never issues or consumes a transfer/start approval. A retry always writes a new slice file and a
new ledger event; an old hash or an old approval cannot be reused.

Usage:
    mars5-run model.stl --scale-longest-mm 150 --operator Blake --object "Rodin star jig"
    mars5-run model.stl --resin clear-green --supports auto
    ... --skip-uvtools        # leaves the job sliced/pending, exit 2; never a pass

The UVtools scan is the mandatory validation gate. Use --skip-uvtools only for a fast structural
run, never to declare a job validated.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

AGENT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_ROOT))

from mars5.artifacts import JobWorkspace, sha256_file  # noqa: E402
from mars5.fixes import classify_attempt, format_actions  # noqa: E402
from mars5.ledger import LedgerError, Mars5Ledger  # noqa: E402
from mars5.paths import data_root, default_db, find_tool, workspace_root  # noqa: E402
from mars5.policy import QUALITY_POLICY  # noqa: E402
from mars5.resins import ResinError, SUPPORTED_PRINTER, resolve_resin  # noqa: E402
from mars5.review import build_review  # noqa: E402

MESH_CHECK = Path(__file__).resolve().with_name("mesh_check.py")
ENCRUST = find_tool("encrust")
UVTOOLS = find_tool("uvtools")
DEFAULT_PRINTER = SUPPORTED_PRINTER
IMAGE_DERIVED_SUFFIXES = {".glb", ".gltf"}


def run(cmd: list[str], timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, cwd=Path.cwd(), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout,
    )


def json_from_stdout(text: str) -> dict[str, Any]:
    """Encrust may print a JSON document among other output; take the last JSON object."""
    text = (text or "").strip()
    if not text:
        return {}
    try:
        value = json.loads(text)
        return value if isinstance(value, dict) else {}
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            try:
                value = json.loads(text[start:end + 1])
                return value if isinstance(value, dict) else {}
            except json.JSONDecodeError:
                pass
    return {}


def parse_uvtools(text: str) -> int | None:
    matches = re.findall(r"Issues:\s*(\d+)", text or "", flags=re.IGNORECASE)
    return int(matches[-1]) if matches else None


def _measurement_summary(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("measurement JSON must be an object")
    dims = data.get("dimensions")
    if not isinstance(dims, list) or not dims:
        raise ValueError("measurement JSON needs a non-empty dimensions list")
    return {
        "path": str(path.resolve()),
        "sha256": sha256_file(path),
        "photo_sha256": (data.get("photo") or {}).get("sha256"),
        "scale_mm_per_px": data.get("scale_mm_per_px"),
        "dimensions": dims,
        "operator_confirmed": bool(data.get("operator_confirmed", False)),
    }


def _write_json(path: Path, data: Any) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    return {"path": str(path), "sha256": sha256_file(path), "bytes": path.stat().st_size}


def _repair(
    *, source: Path, out: Path, report: Path, scale_longest_mm: float | None,
    assume_mm: bool, job: str, db: Path, timeout: int = 300,
) -> tuple[subprocess.CompletedProcess, dict[str, Any]]:
    cmd = [
        sys.executable, str(MESH_CHECK), str(source),
        "--out", str(out), "--report", str(report), "--job", job, "--db", str(db), "--json",
    ]
    if scale_longest_mm is not None:
        cmd += ["--scale-longest-mm", str(scale_longest_mm)]
    if assume_mm:
        cmd += ["--assume-mm"]
    proc = run(cmd, timeout=timeout)
    data = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
    return proc, data


def _inspect(mesh: Path, printer: str) -> tuple[subprocess.CompletedProcess, dict[str, Any]]:
    proc = run([str(ENCRUST), "inspect", str(mesh), "--printer", printer, "--json"], timeout=120)
    return proc, json_from_stdout(proc.stdout)


def _bed_copy(mesh: Path, out: Path) -> Path:
    """Move the inspection copy into positive bed coordinates.

    Encrust's fit check reads the model where it sits, and its plate origin is the front-left
    corner. A model authored around zero would otherwise be reported as outside the plate even
    when its size is well within it. The slice command still receives --center, so this copy only
    makes the pre-slice fit gate agree with the placement the slicer will use.
    """
    import trimesh
    loaded = trimesh.load(str(mesh), force="mesh")
    if isinstance(loaded, trimesh.Scene):
        loaded = loaded.to_mesh()
    loaded.apply_translation(-loaded.bounds[0] + 0.1)
    loaded.export(out)
    return out


def _slice(
    *, mesh: Path, out: Path, printer: str, resin: Path, supports: str, timeout: int = 900,
) -> tuple[subprocess.CompletedProcess, dict[str, Any]]:
    cmd = [
        str(ENCRUST), "slice", str(mesh), "--printer", printer, "--material", str(resin),
        "--center", "--repair", "--orient", "--supports", supports,
        "--remove-islands", "-o", str(out), "--json", "--no-progress",
    ]
    proc = run(cmd, timeout=timeout)
    return proc, json_from_stdout(proc.stdout)


def _uvtools(slice_path: Path, report_path: Path, timeout: int) -> dict[str, Any]:
    started = time.time()
    try:
        proc = run(
            [str(UVTOOLS), "--no-progress", "print-issues", str(slice_path), "-i", "-s"],
            timeout=timeout,
        )
        text = (proc.stdout or "") + (proc.stderr or "")
        report_path.write_text(text, encoding="utf-8")
        return {
            "exit": proc.returncode,
            "issues": parse_uvtools(text),
            "seconds": round(time.time() - started, 2),
            "timeout": False,
            "report": str(report_path),
        }
    except subprocess.TimeoutExpired as exc:
        text = ((exc.stdout or "") if isinstance(exc.stdout, str) else "") + "\nTIMEOUT"
        report_path.write_text(text, encoding="utf-8")
        return {
            "exit": None,
            "issues": None,
            "seconds": round(time.time() - started, 2),
            "timeout": True,
            "report": str(report_path),
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="STL/OBJ/PLY/GLB/GLTF/3MF source mesh")
    parser.add_argument("--operator", default="Blake")
    parser.add_argument("--object", help="human object name (default: file stem)")
    parser.add_argument("--scale-longest-mm", type=float, help="uniform scale to this longest side")
    parser.add_argument("--assume-mm", action="store_true", help="treat unitless input as mm")
    parser.add_argument("--printer", default=DEFAULT_PRINTER,
                        help="only elegoo-mars-5-ultra is supported in this release")
    parser.add_argument("--resin", help="named resin from mars5-resin, or a TOML path")
    parser.add_argument("--resin-name", help="human-readable resin label override")
    parser.add_argument("--supports", choices=["auto", "light", "medium", "heavy"], default="auto",
                        help="initial support strategy; auto is the quality-policy default")
    parser.add_argument("--firmware", help="Mars 5 Ultra firmware version, for the settings sheet")
    parser.add_argument("--vat-temp-c", type=float, help="resin/vat temperature in °C, for the record")
    parser.add_argument("--use", dest="intended_use", help="intended use / load / chemical exposure")
    parser.add_argument("--copies", type=int, default=1, help="production copies")
    parser.add_argument("--priority", choices=["quality", "speed"], default="quality")
    parser.add_argument("--notes", help="operator notes")
    parser.add_argument("--orientation", choices=["auto", "flat", "upright", "operator_review"],
                        default="auto")
    parser.add_argument("--solidity", choices=["solid", "hollow"], default="solid")
    parser.add_argument("--wall-mm", type=float, help="hollow wall thickness")
    parser.add_argument("--drains", choices=["none", "auto", "operator"], default="none")
    parser.add_argument("--calibration-status", choices=["uncalibrated", "coupon_pending", "calibrated"],
                        default="uncalibrated")
    parser.add_argument("--bottle-lot")
    parser.add_argument("--opened")
    parser.add_argument("--expiry")
    parser.add_argument("--resin-brand")
    parser.add_argument("--resin-type")
    parser.add_argument("--resin-color")
    parser.add_argument("--official-row", help="official Elegoo resin row id")
    parser.add_argument("--max-attempts", type=int, default=3)
    parser.add_argument("--no-auto-retry", action="store_true")
    parser.add_argument("--skip-uvtools", action="store_true",
                        help="structural run only; job stays sliced/pending, never validated")
    parser.add_argument("--uvtools-timeout", type=int, default=3600)
    parser.add_argument("--measurement", type=Path,
                        help="measurement JSON from intake/measure.py")
    parser.add_argument("--allow-no-measurement", action="store_true",
                        help="permit a GLB/GLTF without a reference-object measurement")
    parser.add_argument("--db", type=Path, default=default_db())
    args = parser.parse_args(argv)

    source = Path(args.input)
    if not source.is_file():
        print(f"ERROR: input does not exist: {source}", file=sys.stderr)
        return 2
    if args.printer != SUPPORTED_PRINTER:
        print(
            f"ERROR: this release supports only {SUPPORTED_PRINTER}; "
            f"got {args.printer!r}. Other printers are on the roadmap.",
            file=sys.stderr,
        )
        return 2
    if args.max_attempts < 1 or args.max_attempts > 5:
        print("ERROR: --max-attempts must be 1..5", file=sys.stderr)
        return 2

    measurement = None
    if args.measurement:
        try:
            measurement = _measurement_summary(args.measurement)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"ERROR: invalid measurement: {exc}", file=sys.stderr)
            return 2

    source_sha = sha256_file(source)
    needs_measurement = (source.suffix.lower() in IMAGE_DERIVED_SUFFIXES
                         and not args.allow_no_measurement)
    missing_measurement = needs_measurement and measurement is None
    unconfirmed_measurement = (needs_measurement and measurement is not None
                               and not measurement.get("operator_confirmed"))
    if missing_measurement or unconfirmed_measurement:
        # The image-to-3D front end is scale-ambiguous. Do not let it enter the mesh stage without
        # a reference-object measurement, and do not accept an unconfirmed one silently.
        failure = "missing_measurement" if missing_measurement else "unconfirmed_measurement"
        action_text = ("Run intake/measure.py with a photo, reference object and two-point scale."
                       if missing_measurement else
                       "Run intake/measure.py with --confirm after reviewing the annotated photo.")
        intent = {
            "object": args.object or source.stem,
            "use": "closed-loop offline resin job",
            "scale_source": "missing reference-object measurement" if missing_measurement
            else "reference-object measurement not operator-confirmed",
            "source_sha256": source_sha,
            "printer": args.printer,
            "phase": "offline-closed-loop",
            "printer_contact": False,
            "operator_approved": False,
            "measurement": measurement,
        }
        ledger = Mars5Ledger(args.db)
        job_id = ledger.create_job(intent, args.operator, source_sha)
        ws = JobWorkspace(workspace_root() / "jobs", job_id)
        ws.ingest(source, "source")
        action = [{
            "failure_class": failure,
            "message": ("GLB/GLTF image-derived mesh has no reference-object measurement."
                        if missing_measurement else
                        "GLB/GLTF image-derived mesh has an unconfirmed measurement."),
            "severity": "blocking",
            "blocking": True,
            "auto_action": None,
            "operator_action": action_text,
            "evidence": {"source": str(source.resolve()), "sha256": source_sha,
                         "measurement_sha256": (measurement or {}).get("sha256")},
        }]
        ledger.add_event(job_id, "measurement-gate", "contradicted",
                         tool="intake/measure", note=action_text)
        ledger.set_status(job_id, "blocked", failure.replace("_", " "))
        ledger.set_field(job_id, "outcome", f"blocked_{failure}")
        report = {
            "job_id": job_id, "status": "blocked", "actions": action,
            "printer_contact": False, "approval_tokens_used": 0,
        }
        _write_json(ws.path("report", "run-report.json"), report)
        print(json.dumps(report, indent=2))
        ledger.close()
        return 1

    try:
        resin = resolve_resin(args.resin)
    except ResinError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    resin_path = Path(resin["profile"])
    for tool in (ENCRUST, UVTOOLS):
        if tool is None or not Path(tool).is_file():
            print(
                f"ERROR: missing required tool: {tool or 'not found'}. "
                "Run the installer or set MARS5_TOOLS.",
                file=sys.stderr,
            )
            return 2

    scale_mm = None
    scale_source = "authored mesh; no scale applied"
    if args.scale_longest_mm is not None:
        scale_mm = args.scale_longest_mm
        scale_source = f"uniform scale to {scale_mm:g} mm longest side"
    if measurement:
        dims = measurement.get("dimensions") or []
        longest = max((float(d.get("mm") or 0) for d in dims), default=0.0)
        if longest > 0:
            scale_mm = scale_mm or round(longest, 3)
            scale_source = (
                f"photo measurement {measurement['path']} sha256={measurement['sha256']}; "
                f"longest measured dimension {longest:g} mm"
            )

    intent = {
        "object": args.object or source.stem,
        "use": args.intended_use or "closed-loop offline resin job",
        "copies": args.copies,
        "priority": args.priority,
        "notes": args.notes,
        "orientation": args.orientation,
        "solidity": args.solidity,
        "wall_mm": args.wall_mm,
        "drains": args.drains,
        "calibration_status": args.calibration_status,
        "scale_mm": scale_mm,
        "scale_source": scale_source,
        "solid": True,
        "detail": "as supplied; no hollowing",
        "resin": args.resin_name or resin.get("label") or resin["name"],
        "resin_id": resin["name"],
        "resin_profile": str(resin_path.resolve()),
        "resin_profile_sha256": sha256_file(resin_path),
        "resin_metadata": {
            **(resin.get("metadata") or {}),
            **{k: v for k, v in {
                "brand": args.resin_brand, "type": args.resin_type,
                "color": args.resin_color, "lot": args.bottle_lot,
                "opened": args.opened, "expiry": args.expiry,
            }.items() if v},
        },
        "official_resin_row": args.official_row,
        "quality_policy": QUALITY_POLICY,
        "support_strategy": args.supports,
        "firmware": args.firmware,
        "vat_temp_c": args.vat_temp_c,
        "printer": args.printer,
        "phase": "offline-closed-loop",
        "printer_contact": False,
        "operator_approved": False,
        "source_sha256": source_sha,
        "measurement": measurement,
    }

    ledger = Mars5Ledger(args.db)
    job_id = ledger.create_job(intent, args.operator, source_sha)
    ws = JobWorkspace(workspace_root() / "jobs", job_id)
    source_art = ws.ingest(source, "source")
    ledger.add_event(job_id, "ingest", "verified", tool="filesystem",
                     output_sha256=source_art["sha256"],
                     note="source copied into job workspace; original untouched")
    ledger.set_status(job_id, "generated", "source accepted for closed-loop processing")
    print(f"JOB {job_id} SOURCE {source_sha}", file=sys.stderr)

    if ledger.approvals(job_id):
        ledger.set_status(job_id, "blocked", "approval exists before a transfer/start stage")
        ledger.close()
        print("ERROR: approval token present; refusing to run", file=sys.stderr)
        return 1

    artifacts: dict[str, Any] = {"job_id": job_id, "source": source_art,
                                 "printer_contact": False, "approval_tokens_used": 0,
                                 "attempts": []}
    repaired = ws.path("repaired", "attempt-1.stl")
    mesh_report_path = ws.path("report", "mesh-attempt-1.json")
    mesh_proc, mesh_data = _repair(
        source=source, out=repaired, report=mesh_report_path,
        scale_longest_mm=scale_mm, assume_mm=args.assume_mm,
        job=job_id, db=args.db,
    )
    artifacts["mesh"] = {"exit": mesh_proc.returncode, "report": str(mesh_report_path),
                         "sha256": mesh_data.get("output", {}).get("file_sha256")}
    ledger.add_event(job_id, "mesh-repair",
                     "verified" if mesh_proc.returncode == 0 else "contradicted",
                     tool="pymeshlab", tool_version=(mesh_data.get("tools") or {}).get("pymeshlab"),
                     input_sha256=source_sha,
                     output_sha256=(mesh_data.get("output") or {}).get("file_sha256"),
                     note=f"mesh_check exit={mesh_proc.returncode}")
    if mesh_proc.returncode != 0 or not repaired.exists():
        ledger.set_status(job_id, "blocked", "mesh repair/scale failed")
        ledger.set_field(job_id, "outcome", "blocked_mesh")
        artifacts["status"] = "blocked"
        artifacts["actions"] = [{
            "failure_class": "mesh_repair_failed",
            "message": "mesh_check did not produce a printable repaired mesh",
            "severity": "blocking", "blocking": True, "auto_action": None,
            "operator_action": "Inspect the mesh report; repair topology manually or choose another source.",
            "evidence": {"exit": mesh_proc.returncode, "stderr": mesh_proc.stderr[-1000:]},
        }]
        _write_json(ws.path("report", "run-report.json"), artifacts)
        print(json.dumps(artifacts, indent=2))
        ledger.close()
        return 1
    ledger.set_status(job_id, "repaired", "pymeshlab repair/scale complete")

    inspect_proc, inspect = _inspect(
        _bed_copy(repaired, ws.path("repaired", "attempt-1.bed.stl")),
        args.printer,
    )
    fit = inspect.get("fit") or {}
    ledger.add_event(job_id, "plate-fit",
                     "verified" if fit.get("fits") else "contradicted",
                     tool="encrust", tool_version="0.9.0",
                     input_sha256=sha256_file(repaired),
                     note=json.dumps(fit))
    artifacts["inspect"] = inspect
    if not fit.get("fits"):
        classifier = classify_attempt(
            {"status": "ok", "fit": fit, "repair": inspect.get("repair") or {},
             "cured": {}, "supports": {}},
            uv={"issues": 0, "exit": 0},
        )
        ledger.set_status(job_id, "blocked", "plate fit failed")
        ledger.set_field(job_id, "outcome", "blocked_plate_fit")
        artifacts.update({"status": "blocked", "actions": classifier["actions"],
                          "classification": classifier, "fit": fit})
        _write_json(ws.path("report", "run-report.json"), artifacts)
        print(json.dumps(artifacts, indent=2))
        ledger.close()
        return 1
    ledger.set_status(job_id, "prepared", "plate fit verified; supports/slice next")

    supports_profile = args.supports
    last_slice_sha: str | None = None
    final_status = "blocked"
    for attempt in range(1, args.max_attempts + 1):
        slice_path = ws.path("slice", f"attempt-{attempt}.goo")
        slice_proc, slice_json = _slice(
            mesh=repaired, out=slice_path, printer=args.printer,
            resin=resin_path, supports=supports_profile,
        )
        slice_exists = slice_path.exists()
        slice_sha = sha256_file(slice_path) if slice_exists else None
        if slice_sha:
            last_slice_sha = slice_sha
            ledger.set_field(job_id, "slice_sha256", slice_sha)
        ledger.add_event(job_id, f"slice-attempt-{attempt}",
                         "verified" if slice_proc.returncode == 0 and slice_exists else "contradicted",
                         tool="encrust", tool_version="0.9.0",
                         input_sha256=sha256_file(repaired),
                         output_sha256=slice_sha,
                         note=f"supports={supports_profile}; exit={slice_proc.returncode}")
        if attempt == 1 and slice_proc.returncode == 0 and slice_exists:
            ledger.set_status(job_id, "sliced", "first slice written")

        uv = None
        if not args.skip_uvtools and slice_exists:
            uv = _uvtools(slice_path, ws.path("report", f"uvtools-attempt-{attempt}.txt"),
                          args.uvtools_timeout)
            ledger.add_event(job_id, f"uvtools-issues-attempt-{attempt}",
                             "verified" if uv.get("issues") == 0 and not uv.get("timeout")
                             else "contradicted",
                             tool="UVtoolsCmd", tool_version="7.2.0",
                             input_sha256=slice_sha,
                             note=(f"issues={uv.get('issues')}; exit={uv.get('exit')}; "
                                   f"timeout={uv.get('timeout')}; seconds={uv.get('seconds')}"))

        normalized = dict(slice_json or {})
        normalized["_slice_exit"] = slice_proc.returncode
        normalized["_slice_exists"] = slice_exists
        classifier = classify_attempt(normalized, uv=uv, attempt=attempt,
                                      max_attempts=args.max_attempts)
        attempt_report = {
            "attempt": attempt,
            "supports_profile": supports_profile,
            "slice_path": str(slice_path),
            "slice_sha256": slice_sha,
            "slice_bytes": slice_path.stat().st_size if slice_exists else 0,
            "slice_exit": slice_proc.returncode,
            "slice_stderr_tail": (slice_proc.stderr or "")[-1000:],
            "slice_summary": {key: slice_json.get(key) for key in
                              ("status", "fit", "cured", "supports", "repair", "slicing")},
            "uvtools": uv,
            "classification": classifier,
        }
        artifacts["attempts"].append(attempt_report)
        artifacts["classification"] = classifier
        artifacts["actions"] = classifier["actions"]
        print(f"ATTEMPT {attempt}: {classifier['summary']} "
              f"auto={classifier['auto_action']}", file=sys.stderr)

        if not classifier["actions"]:
            final_status = "validated"
            ledger.set_status(job_id, "validated",
                              "offline checks and UVtools passed; not physically validated")
            ledger.set_field(job_id, "outcome", "validated_offline")
            break
        if classifier["blocking"] or classifier["pending"]:
            final_status = "blocked" if classifier["blocking"] else "pending"
            if final_status == "blocked":
                ledger.set_status(job_id, "blocked", "closed-loop checks require operator action")
                ledger.set_field(job_id, "outcome", "blocked_" + classifier["actions"][0]["failure_class"])
            else:
                ledger.set_field(job_id, "outcome", "pending_uvtools")
            break
        auto = classifier.get("auto_action")
        if not auto or args.no_auto_retry or attempt >= args.max_attempts:
            final_status = "blocked"
            ledger.set_status(job_id, "blocked", "no safe automatic action remains")
            ledger.set_field(job_id, "outcome", "blocked_" + classifier["actions"][0]["failure_class"])
            break
        if auto.get("kind") == "reslice" and supports_profile != "auto":
            final_status = "blocked"
            ledger.set_status(job_id, "blocked",
                              f"support strategy {supports_profile} failed validation; "
                              "operator decision required before changing it")
            ledger.set_field(job_id, "outcome", "blocked_support_strategy")
            break
        ledger.add_event(job_id, "fix-action", "inferred", tool="mars5.fixes",
                         note=json.dumps(auto))
        if auto.get("kind") == "reslice":
            supports_profile = auto.get("supports") or "auto"
            continue
        if auto.get("kind") == "repair_mesh":
            repaired = ws.path("repaired", f"attempt-{attempt + 1}.stl")
            mesh_report_path = ws.path("report", f"mesh-attempt-{attempt + 1}.json")
            mesh_proc, mesh_data = _repair(
                source=source, out=repaired, report=mesh_report_path,
                scale_longest_mm=scale_mm, assume_mm=args.assume_mm,
                job=job_id, db=args.db,
            )
            ledger.add_event(job_id, f"mesh-repair-attempt-{attempt + 1}",
                             "verified" if mesh_proc.returncode == 0 else "contradicted",
                             tool="pymeshlab",
                             note=f"exit={mesh_proc.returncode}; report={mesh_report_path}")
            if mesh_proc.returncode != 0:
                final_status = "blocked"
                ledger.set_status(job_id, "blocked", "automatic mesh repair failed")
                ledger.set_field(job_id, "outcome", "blocked_mesh")
                break
            continue
        final_status = "blocked"
        ledger.set_status(job_id, "blocked", f"unknown auto action {auto.get('kind')!r}")
        ledger.set_field(job_id, "outcome", "blocked_unknown_auto_action")
        break

    artifacts["status"] = final_status
    artifacts["slice_sha256"] = last_slice_sha
    report_art = _write_json(ws.path("report", "run-report.json"), artifacts)
    artifacts["run_report"] = report_art
    try:
        artifacts["review"] = build_review(job_id, db=args.db, agent_root=data_root())
        report_art = _write_json(ws.path("report", "run-report.json"), artifacts)
        artifacts["run_report"] = report_art
    except Exception as exc:  # review generation must not invalidate a good print file
        artifacts["review_error"] = str(exc)
        _write_json(ws.path("report", "run-report.json"), artifacts)
    print(json.dumps(artifacts, indent=2))
    print(format_actions(artifacts.get("classification", {})), file=sys.stderr)
    ledger.close()
    return 0 if final_status == "validated" else (2 if final_status == "pending" else 1)


if __name__ == "__main__":
    raise SystemExit(main())
