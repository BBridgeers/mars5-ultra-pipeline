"""Local intake GUI for the Mars 5 Ultra pipeline.

Run:
    mars5-intake                 # opens http://127.0.0.1:8765/
    python -m mars5.gui --no-browser

The server binds to localhost only. It accepts one source file, saves a complete intake package
under <MARS5_HOME>/inbox/<request_id>/, generates a candidate resin profile from the official
Elegoo Mars 5 Ultra table, and returns the exact ``mars5-run`` command. It never contacts a
printer and never runs a slicer automatically.

The UI supports drag-and-drop images, meshes and already-sliced files, a searchable official
resin selector, and the operator fields listed in ``docs/INTAKE.md``.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import html
import json
import mimetypes
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import tomllib
import uuid
import webbrowser
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .image_to_3d import ImageBackendError, generate as generate_image_mesh
from .paths import data_root, default_db, package_root, workspace_root
from . import runner as run_queue

MAX_UPLOAD = 100 * 1024 * 1024
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
MESH_SUFFIXES = {".stl", ".obj", ".ply", ".glb", ".gltf", ".3mf"}
SLICED_SUFFIXES = {".goo", ".ctb"}
SUPPORTED = IMAGE_SUFFIXES | MESH_SUFFIXES | SLICED_SUFFIXES
STAGE = {**{s: "image" for s in IMAGE_SUFFIXES},
         **{s: "mesh" for s in MESH_SUFFIXES},
         **{s: "sliced" for s in SLICED_SUFFIXES}}


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, indent=2, sort_keys=True).encode("utf-8")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_stem(name: str) -> str:
    stem = Path(name).stem
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", stem).strip("-._")
    return stem[:80] or "source"


def _resin_rows() -> list[dict[str, Any]]:
    path = Path(__file__).resolve().parent / "data" / "elegoo_resins.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("rows") or []


def _resin_by_id(resin_id: str) -> dict[str, Any]:
    for row in _resin_rows():
        if row.get("id") == resin_id:
            return row
    raise ValueError(f"unknown official resin row: {resin_id}")


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    raise TypeError(f"unsupported TOML value: {type(value)!r}")


def _toml_dump(data: dict[str, Any], prefix: str = "") -> str:
    lines: list[str] = []
    scalars = {k: v for k, v in data.items() if not isinstance(v, dict)}
    tables = {k: v for k, v in data.items() if isinstance(v, dict)}
    for key, value in scalars.items():
        lines.append(f"{key} = {_toml_value(value)}")
    for key, value in tables.items():
        name = f"{prefix}.{key}" if prefix else key
        lines.extend(["", f"[{name}]"])
        lines.append(_toml_dump(value, name))
    return "\n".join(lines).rstrip() + "\n"


def _candidate_profile(row: dict[str, Any], out: Path) -> dict[str, Any]:
    template = Path(__file__).resolve().parent / "data" / "bench_resin.toml"
    data = tomllib.loads(template.read_text(encoding="utf-8"))
    layer = float(row.get("layer_height_mm") or 0.05)
    normal = row.get("normal_exposure_mid_s")
    bottom = row.get("bottom_exposure_mid_s")
    if normal is None or bottom is None:
        raise ValueError("selected official resin row lacks usable exposure values")
    data["name"] = f"Elegoo {row['type']} {row['color']} — official candidate"
    data["layer_height_mm"] = layer
    data["exposure_s"] = float(normal)
    data["bottom_exposure_s"] = float(bottom)
    data["bottom_layers"] = 2
    data["last_printer"] = "elegoo-mars-5-ultra"
    data.setdefault("details", {})["kind"] = f"{row['type']} / {row['color']}"
    data["details"]["notes"] = "Generated from the official Elegoo Mars 5 Ultra table; calibrate before production."
    data.setdefault("waits", {})["after_retract_s"] = float(row.get("rest_after_retract_s") or 0.5)
    out.write_text(_toml_dump(data), encoding="utf-8")
    return data


def _command_for(stage: str, source: Path, fields: dict[str, Any],
                 profile: Path) -> str | None:
    if stage == "image":
        return None
    if stage == "sliced":
        return None
    args = [
        "mars5-run", shlex.quote(str(source)),
        "--operator", shlex.quote(str(fields.get("operator") or "operator")),
        "--object", shlex.quote(str(fields.get("object") or source.stem)),
        "--resin", shlex.quote(str(profile)),
        "--max-attempts", "3",
    ]
    if fields.get("scale_longest_mm"):
        args += ["--scale-longest-mm", str(fields["scale_longest_mm"])]
    if fields.get("assume_mm"):
        args += ["--assume-mm"]
    if fields.get("supports"):
        args += ["--supports", str(fields["supports"])]
    if fields.get("firmware"):
        args += ["--firmware", shlex.quote(str(fields["firmware"]))]
    if fields.get("vat_temp_c"):
        args += ["--vat-temp-c", str(fields["vat_temp_c"])]
    if fields.get("use"):
        args += ["--use", shlex.quote(str(fields["use"]))]
    if fields.get("copies") and str(fields["copies"]) != "1":
        args += ["--copies", str(fields["copies"])]
    if fields.get("priority") and fields["priority"] != "quality":
        args += ["--priority", str(fields["priority"])]
    if fields.get("notes"):
        args += ["--notes", shlex.quote(str(fields["notes"]))]
    if fields.get("orientation") and fields["orientation"] != "auto":
        args += ["--orientation", str(fields["orientation"])]
    if fields.get("solidity") and fields["solidity"] != "solid":
        args += ["--solidity", str(fields["solidity"])]
    if fields.get("wall_mm"):
        args += ["--wall-mm", str(fields["wall_mm"])]
    if fields.get("drains") and fields["drains"] != "none":
        args += ["--drains", str(fields["drains"])]
    if fields.get("calibration_status"):
        args += ["--calibration-status", str(fields["calibration_status"])]
    if fields.get("bottle_lot"):
        args += ["--bottle-lot", shlex.quote(str(fields["bottle_lot"]))]
    if fields.get("opened"):
        args += ["--opened", str(fields["opened"])]
    if fields.get("expiry"):
        args += ["--expiry", str(fields["expiry"])]
    if fields.get("measurement_path"):
        args += ["--measurement", shlex.quote(str(fields["measurement_path"]))]
    if fields.get("resin_brand"):
        args += ["--resin-brand", shlex.quote(str(fields["resin_brand"]))]
    if fields.get("resin_type"):
        args += ["--resin-type", shlex.quote(str(fields["resin_type"]))]
    if fields.get("resin_color"):
        args += ["--resin-color", shlex.quote(str(fields["resin_color"]))]
    if fields.get("official_row"):
        args += ["--official-row", shlex.quote(str(fields["official_row"]))]
    return " ".join(args)


def _intake(payload: dict[str, Any]) -> dict[str, Any]:
    filename = str(payload.get("filename") or "")
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError(
            f"unsupported file type {suffix or '(none)'}; "
            f"accepted: {', '.join(sorted(SUPPORTED))}"
        )
    encoded = payload.get("data_base64")
    if not isinstance(encoded, str) or not encoded:
        raise ValueError("file data is missing")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("file data is not valid base64") from exc
    if len(raw) > MAX_UPLOAD:
        raise ValueError(f"file exceeds {MAX_UPLOAD // (1024 * 1024)} MB")
    if not raw:
        raise ValueError("file is empty")
    fields = payload.get("fields")
    if not isinstance(fields, dict):
        raise ValueError("fields object is required")
    for required in ("operator", "object"):
        if not str(fields.get(required) or "").strip():
            raise ValueError(f"{required} is required")
    if not fields.get("physical_ack"):
        raise ValueError("the physical-validation acknowledgement is required")
    resin_id = str(payload.get("resin_id") or "")
    row = _resin_by_id(resin_id)
    stage = STAGE[suffix]
    request_id = uuid.uuid4().hex
    request_dir = data_root() / "inbox" / request_id
    request_dir.mkdir(parents=True, exist_ok=False)
    source = request_dir / f"{_safe_stem(filename)}{suffix}"
    source.write_bytes(raw)
    profile_path = request_dir / "resin.toml"
    _candidate_profile(row, profile_path)
    measurement_result = None
    if stage == "image":
        points = fields.get("measurement_points")
        known_mm = fields.get("reference_known_mm")
        if isinstance(points, list) and len(points) == 4 and known_mm:
            try:
                from intake.measure import measure as measure_photo
                spec = {
                    "reference": {
                        "kind": str(fields.get("reference_kind") or "custom"),
                        "label": str(fields.get("reference_kind") or "reference"),
                        "known_mm": float(known_mm),
                        "points": [points[0], points[1]],
                    },
                    "dimensions": [{
                        "name": "object_measure",
                        "points": [points[2], points[3]],
                    }],
                    "operator_confirmed": True,
                }
                measurement_result = measure_photo(
                    source, spec, out_dir=request_dir / "measurement",
                    operator_confirmed=True,
                )
                fields["measurement_path"] = measurement_result["measurement_json"]
            except (ValueError, OSError, json.JSONDecodeError) as exc:
                raise ValueError(f"measurement could not be generated: {exc}") from exc
    command = _command_for(stage, source, fields, profile_path)
    warnings: list[str] = []
    if stage == "image":
        warnings.append(
            "Image is at the image-to-3D stage. Choose a free backend and use Run pipeline; "
            "the adapter generates a GLB/STL, then the mesh gate starts. The free Space may queue."
        )
        if fields.get("cloud_consent") != "yes":
            warnings.append("Cloud image generation consent is not recorded.")
    if stage == "sliced":
        warnings.append(
            "Already-sliced .goo/.ctb intake is recognized but not queued in this release; "
            "use mars5-review/mars5-usb against an existing job."
        )
    if stage == "mesh":
        warnings.append(
            "This release supports the Elegoo Mars 5 Ultra only. The resin profile is an "
            "official-table candidate and must be calibrated on the printer."
        )
    intake = {
        "schema": 1,
        "request_id": request_id,
        "created_at": _now(),
        "stage": stage,
        "printer": "elegoo-mars-5-ultra",
        "printer_only": True,
        "source": {
            "filename": filename,
            "path": str(source.resolve()),
            "suffix": suffix,
            "bytes": len(raw),
            "sha256": _sha(raw),
        },
        "fields": fields,
        "resin": {
            "official_row_id": row["id"],
            "label": row["label"],
            "type": row["type"],
            "color": row["color"],
            "notes": row.get("notes", ""),
            "official_ranges": {
                "bottom_exposure_s": row.get("bottom_exposure_range"),
                "normal_exposure_s": row.get("normal_exposure_range"),
                "layer_height_mm": row.get("layer_height_mm"),
            },
            "generated_profile": str(profile_path.resolve()),
            "generated_profile_sha256": _sha(profile_path.read_bytes()),
            "status": "candidate — calibrate before production",
        },
        "command": command,
        "warnings": warnings,
        "printer_contact": False,
        "physical_validation": "NOT PERFORMED — intake only",
    }
    intake_path = request_dir / "intake.json"
    intake_path.write_text(json.dumps(intake, indent=2, sort_keys=True), encoding="utf-8")
    manifest = {
        "schema": 1,
        "request_id": request_id,
        "source_sha256": intake["source"]["sha256"],
        "intake_sha256": _sha(intake_path.read_bytes()),
        "profile_sha256": intake["resin"]["generated_profile_sha256"],
        "command": command,
    }
    (request_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {
        "request_id": request_id,
        "request_dir": str(request_dir.resolve()),
        "source": str(source.resolve()),
        "intake_json": str(intake_path.resolve()),
        "resin_profile": str(profile_path.resolve()),
        "command": command,
        "warnings": warnings,
        "stage": stage,
        "resin": intake["resin"],
        "measurement": measurement_result,
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "Mars5Intake/0.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        if os.environ.get("MARS5_GUI_VERBOSE"):
            super().log_message(fmt, *args)

    def _send(self, status: int, data: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _json(self, status: int, value: Any) -> None:
        self._send(status, _json_bytes(value), "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        root = Path(__file__).resolve().parent / "ui"
        if path == "/":
            self._send(HTTPStatus.OK, (root / "index.html").read_bytes(), "text/html; charset=utf-8")
            return
        if path in ("/app.js", "/style.css"):
            ctype = "application/javascript; charset=utf-8" if path.endswith(".js") else "text/css; charset=utf-8"
            self._send(HTTPStatus.OK, (root / path.lstrip("/")).read_bytes(), ctype)
            return
        if path == "/api/resins":
            self._json(HTTPStatus.OK, json.loads((Path(__file__).resolve().parent / "data" / "elegoo_resins.json").read_text(encoding="utf-8")))
            return
        if path == "/api/config":
            self._json(HTTPStatus.OK, {
                "printer": "elegoo-mars-5-ultra",
                "printer_only": True,
                "roadmap": "other printers and resin types",
                "max_upload_mb": MAX_UPLOAD // (1024 * 1024),
            })
            return
        if path == "/api/health":
            self._json(HTTPStatus.OK, {"ok": True, "time": _now()})
            return
        if path.startswith("/api/run/"):
            request_id = path.rsplit("/", 1)[-1]
            try:
                self._json(HTTPStatus.OK, run_queue.status(request_id))
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                self._json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
            return
        self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path not in ("/api/intake", "/api/run", "/api/signoff", "/api/usb",
                        "/api/job/signoff", "/api/job/usb"):
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0 or length > MAX_UPLOAD * 2:
                raise ValueError("request is empty or too large")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("request must be a JSON object")
            if path == "/api/intake":
                result = _intake(payload)
            elif path == "/api/run":
                request_id = str(payload.get("request_id") or "")
                result = run_queue.start(request_id)
            elif path == "/api/signoff":
                result = run_queue.signoff(
                    str(payload.get("request_id") or ""),
                    operator=str(payload.get("operator") or ""),
                    ack=bool(payload.get("ack")),
                    accept_unknown=bool(payload.get("accept_unknown")),
                    tweaks=str(payload.get("tweaks") or ""),
                )
            elif path == "/api/job/signoff":
                result = run_queue.signoff_job(
                    str(payload.get("job_id") or ""),
                    operator=str(payload.get("operator") or ""),
                    ack=bool(payload.get("ack")),
                    accept_unknown=bool(payload.get("accept_unknown")),
                    tweaks=str(payload.get("tweaks") or ""),
                )
            elif path == "/api/job/usb":
                result = run_queue.export_job(
                    str(payload.get("job_id") or ""),
                    str(payload.get("dest") or ""),
                )
            else:
                result = run_queue.export_usb(
                    str(payload.get("request_id") or ""),
                    str(payload.get("dest") or ""),
                )
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        self._json(HTTPStatus.OK, result)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mars5-intake", description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        print("WARNING: this intake server has no authentication; bind to localhost only.", file=sys.stderr)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    url = f"http://{args.host}:{args.port}/"
    print(f"Mars 5 Ultra intake: {url}")
    print("Localhost only; no printer contact. Ctrl-C to stop.")
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
