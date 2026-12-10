"""Background execution helpers for the local intake server."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from .image_to_3d import ImageBackendError, generate as generate_image_mesh
from .paths import data_root, default_db, default_resin

RUNS: dict[str, dict[str, Any]] = {}
LOCK = threading.Lock()


def _status_path(request_dir: Path) -> Path:
    return request_dir / "run-status.json"


def _write_status(request_dir: Path, **values: Any) -> None:
    path = _status_path(request_dir)
    current = {}
    if path.is_file():
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            current = {}
    current.update(values)
    current["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    path.write_text(json.dumps(current, indent=2), encoding="utf-8")


def _load_request(request_id: str) -> tuple[Path, dict[str, Any]]:
    request_dir = data_root() / "inbox" / request_id
    intake_path = request_dir / "intake.json"
    if not intake_path.is_file():
        raise FileNotFoundError(f"unknown request: {request_id}")
    return request_dir, json.loads(intake_path.read_text(encoding="utf-8"))


def _args_for_run(intake: dict[str, Any], source: Path) -> list[str]:
    fields = intake.get("fields") or {}
    resin = (intake.get("resin") or {}).get("generated_profile")
    args = [
        sys.executable, "-m", "bench.run_job", str(source),
        "--operator", str(fields.get("operator") or "operator"),
        "--object", str(fields.get("object") or source.stem),
        "--resin", str(resin),
        "--db", str(default_db()),
        "--supports", str(fields.get("supports") or "auto"),
    ]
    if fields.get("scale_longest_mm"):
        args += ["--scale-longest-mm", str(fields["scale_longest_mm"])]
    if fields.get("assume_mm"):
        args += ["--assume-mm"]
    if fields.get("use"):
        args += ["--use", str(fields["use"])]
    if fields.get("copies"):
        args += ["--copies", str(fields["copies"])]
    if fields.get("priority"):
        args += ["--priority", str(fields["priority"])]
    if fields.get("notes"):
        args += ["--notes", str(fields["notes"])]
    if fields.get("orientation"):
        args += ["--orientation", str(fields["orientation"])]
    if fields.get("solidity"):
        args += ["--solidity", str(fields["solidity"])]
    if fields.get("wall_mm"):
        args += ["--wall-mm", str(fields["wall_mm"])]
    if fields.get("drains"):
        args += ["--drains", str(fields["drains"])]
    if fields.get("firmware"):
        args += ["--firmware", str(fields["firmware"])]
    if fields.get("vat_temp_c"):
        args += ["--vat-temp-c", str(fields["vat_temp_c"])]
    if fields.get("calibration_status"):
        args += ["--calibration-status", str(fields["calibration_status"])]
    if fields.get("bottle_lot"):
        args += ["--bottle-lot", str(fields["bottle_lot"])]
    if fields.get("opened"):
        args += ["--opened", str(fields["opened"])]
    if fields.get("expiry"):
        args += ["--expiry", str(fields["expiry"])]
    if fields.get("resin_brand"):
        args += ["--resin-brand", str(fields["resin_brand"])]
    if fields.get("resin_type"):
        args += ["--resin-type", str(fields["resin_type"])]
    if fields.get("resin_color"):
        args += ["--resin-color", str(fields["resin_color"])]
    if fields.get("official_row"):
        args += ["--official-row", str(fields["official_row"])]
    measurement = fields.get("measurement_path")
    if measurement:
        args += ["--measurement", str(measurement)]
    return args


def _job_id_from_log(text: str) -> str | None:
    match = re.search(r'"job_id"\s*:\s*"([0-9a-f]{32})"', text)
    if match:
        return match.group(1)
    match = re.search(r"\bJOB\s+([0-9a-f]{32})\b", text)
    return match.group(1) if match else None


def _run(request_id: str) -> None:
    request_dir, intake = _load_request(request_id)
    fields = intake.get("fields") or {}
    source = Path(intake["source"]["path"])
    _write_status(request_dir, status="running", stage=intake.get("stage"),
                  message="Starting local pipeline")
    try:
        if intake.get("stage") == "image":
            measurement = fields.get("measurement_path")
            if not measurement or not Path(measurement).is_file():
                _write_status(request_dir, status="needs_measurement",
                              message="Complete the reference measurement first.")
                return
            backend = fields.get("image_backend") or "none"
            if backend == "none":
                _write_status(request_dir, status="needs_backend",
                              message="Choose a free image-to-3D backend.")
                return
            if fields.get("cloud_consent") != "yes":
                _write_status(request_dir, status="needs_consent",
                              message="Cloud image generation consent is required.")
                return
            _write_status(request_dir, status="running", stage="image-to-3d",
                          message=f"Generating mesh with {backend}; a free Space may queue.")
            result = generate_image_mesh(
                source, backend=backend, out_dir=request_dir / "generated",
                consent=True,
            )
            source = Path(result.mesh_path)
            intake["generated_mesh"] = result.as_dict()
            (request_dir / "intake.json").write_text(
                json.dumps(intake, indent=2, sort_keys=True), encoding="utf-8")
            _write_status(request_dir, stage="mesh", message="Mesh generated; starting mesh gate")
        if intake.get("stage") == "sliced":
            _write_status(request_dir, status="not_supported",
                          message="Existing-slice re-queuing is not implemented.")
            return
        args = _args_for_run(intake, source)
        log_path = request_dir / "run.log"
        with log_path.open("w", encoding="utf-8") as log:
            log.write("$ " + " ".join(args) + "\n\n")
            log.flush()
            proc = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT,
                                    cwd=str(Path(__file__).resolve().parents[1]),
                                    env=os.environ.copy())
            code = proc.wait()
        text = log_path.read_text(encoding="utf-8", errors="replace")
        job_id = _job_id_from_log(text)
        if code == 0:
            _write_status(request_dir, status="complete", exit_code=code,
                          job_id=job_id, log=str(log_path),
                          message="Pipeline complete; review and sign off.")
        else:
            _write_status(request_dir, status="failed", exit_code=code,
                          job_id=job_id, log=str(log_path),
                          message="Pipeline stopped; inspect the log.")
    except (ImageBackendError, OSError, ValueError, subprocess.SubprocessError) as exc:
        _write_status(request_dir, status="failed", message=str(exc))


def start(request_id: str) -> dict[str, Any]:
    _load_request(request_id)
    with LOCK:
        existing = RUNS.get(request_id)
        if existing and existing.get("thread") and existing["thread"].is_alive():
            return {"request_id": request_id, "status": "already_running"}
        thread = threading.Thread(target=_run, args=(request_id,), daemon=True)
        RUNS[request_id] = {"thread": thread, "started": time.time()}
        thread.start()
    return {"request_id": request_id, "status": "started"}


def status(request_id: str) -> dict[str, Any]:
    request_dir, intake = _load_request(request_id)
    path = _status_path(request_dir)
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        data = {"request_id": request_id, "status": "saved",
                "stage": intake.get("stage")}
    data["request_id"] = request_id
    data.setdefault("command", intake.get("command"))
    data.setdefault("source", intake.get("source"))
    data.setdefault("resin", intake.get("resin"))
    return data


def signoff_job(job_id: str, *, operator: str, ack: bool, accept_unknown: bool,
                tweaks: str = "") -> dict[str, Any]:
    args = [sys.executable, "-m", "bench.signoff", "--job", job_id,
            "--operator", operator]
    if ack:
        args.append("--ack")
    if accept_unknown:
        args.append("--accept-unknown")
    if tweaks:
        args += ["--tweaks", tweaks]
    proc = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=str(Path(__file__).resolve().parents[1]),
                          env=os.environ.copy())
    return {"exit_code": proc.returncode, "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-4000:]}


def export_job(job_id: str, dest: str) -> dict[str, Any]:
    target = Path(dest).expanduser()
    if not target.is_dir():
        raise ValueError(f"destination is not a directory: {target}")
    proc = subprocess.run(
        [sys.executable, "-m", "bench.export_usb", "--job", job_id, "--dest", str(target)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(Path(__file__).resolve().parents[1]), env=os.environ.copy(),
    )
    return {"exit_code": proc.returncode, "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-4000:]}


def signoff(request_id: str, *, operator: str, ack: bool, accept_unknown: bool,
            tweaks: str = "") -> dict[str, Any]:
    request_dir, intake = _load_request(request_id)
    data = status(request_id)
    job_id = data.get("job_id")
    if not job_id:
        raise ValueError("run the job before signing off")
    return signoff_job(job_id, operator=operator, ack=ack,
                       accept_unknown=accept_unknown, tweaks=tweaks)


def export_usb(request_id: str, dest: str) -> dict[str, Any]:
    request_dir, intake = _load_request(request_id)
    data = status(request_id)
    job_id = data.get("job_id")
    if not job_id:
        raise ValueError("run the job before exporting")
    return export_job(job_id, dest)
