"""Exact suggested print settings and human-readable print sheet.

The settings sheet is generated from the job intent, the selected resin TOML, the Encrust slice
report and the UVtools report. It lists every field the job actually has, marks unknown values
explicitly, and is required by the sign-off gate before manual USB export.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any

from .artifacts import sha256_file
from .ledger import Mars5Ledger

UNKNOWN = "UNKNOWN — confirm"
BUILD_VOLUME_MM = [153.36, 77.76, 165.0]


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _latest(files: list[Path], pattern: str) -> Path | None:
    candidates = [p for p in files if p.match(pattern) and p.is_file()]
    return max(candidates, key=lambda p: p.stat().st_mtime) if candidates else None


def _slice_data(root: Path) -> dict[str, Any]:
    run = _read_json(root / "report" / "run-report.json")
    attempts = run.get("attempts") or []
    if attempts:
        return attempts[-1].get("slice_summary") or {}
    path = _latest(list((root / "report").glob("*slice*.json")), "*")
    if path:
        data = _read_json(path)
        nested = data.get("slice") or {}
        if isinstance(nested.get("json"), dict):
            return nested["json"]
        if data.get("cured") or data.get("fit"):
            return data
    return {}


def _uvtools(root: Path) -> dict[str, Any]:
    run = _read_json(root / "report" / "run-report.json")
    attempts = run.get("attempts") or []
    if attempts and attempts[-1].get("uvtools"):
        return attempts[-1]["uvtools"]
    path = _latest(list((root / "report").glob("*uvtools*.txt")), "*")
    if path:
        import re
        text = path.read_text(encoding="utf-8", errors="replace")
        match = re.findall(r"Issues:\s*(\d+)", text, flags=re.IGNORECASE)
        return {"issues": int(match[-1]) if match else None, "report": str(path)}
    return {}


def _profile(path: Path | None) -> dict[str, Any]:
    if not path or not path.is_file():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def _raw(value: Any) -> Any:
    if value is None or value == "":
        return UNKNOWN
    return value


def build_settings(job_id: str, *, db: Path, agent_root: Path) -> dict[str, Any]:
    ledger = Mars5Ledger(db)
    job = ledger.job(job_id)
    ledger.close()
    intent = json.loads(job.get("intent_json") or "{}")
    root = agent_root / "workspace/jobs" / job_id
    slice_data = _slice_data(root)
    uv = _uvtools(root)
    profile_path = Path(intent["resin_profile"]).expanduser() if intent.get("resin_profile") else None
    profile = _profile(profile_path)
    waits = profile.get("waits") or {}
    fit = slice_data.get("fit") or {}
    cured = slice_data.get("cured") or {}
    supports = slice_data.get("supports") or {}
    slicing = slice_data.get("slicing") or {}
    oriented = slice_data.get("oriented") or {}
    resin_meta = intent.get("resin_metadata") or {}
    measurement = intent.get("measurement") or {}
    fields: list[dict[str, Any]] = []

    def add(group: str, key: str, label: str, value: Any, source: str) -> None:
        fields.append({
            "group": group,
            "key": key,
            "label": label,
            "value": _raw(value),
            "source": source,
        })

    add("Printer", "printer", "Printer", intent.get("printer") or "Elegoo Mars 5 Ultra",
        "intent / fixed")
    add("Printer", "build_volume_mm", "Build volume X × Y × Z (mm)", BUILD_VOLUME_MM,
        "Mars 5 Ultra documented build volume")
    add("Printer", "firmware", "Firmware version", intent.get("firmware"), "operator intake")
    add("Printer", "vat_temp_c", "Vat / resin temperature (°C)", intent.get("vat_temp_c"),
        "operator intake")
    add("Printer", "layer_height_mm", "Layer height (mm)", profile.get("layer_height_mm"),
        "resin profile" if profile else "UNKNOWN — profile missing")
    add("Print settings", "exposure_s", "Normal exposure (s)", profile.get("exposure_s"),
        "resin profile (candidate or calibrated)")
    add("Print settings", "bottom_exposure_s", "Bottom exposure (s)", profile.get("bottom_exposure_s"),
        "resin profile (candidate or calibrated)")
    add("Print settings", "bottom_layers", "Bottom layers", profile.get("bottom_layers"),
        "resin profile")
    add("Print settings", "lift_distance_mm", "Lift distance (mm)", profile.get("lift_distance_mm"),
        "resin/printer profile")
    add("Print settings", "lift_speed_mm_min", "Lift speed (mm/min)", profile.get("lift_speed_mm_min"),
        "resin/printer profile")
    add("Print settings", "retract_distance_mm", "Retract distance (mm)",
        profile.get("retract_distance_mm"), "resin/printer profile")
    add("Print settings", "retract_speed_mm_min", "Retract speed (mm/min)",
        profile.get("retract_speed_mm_min"), "resin/printer profile")
    add("Print settings", "rest_after_retract_s", "Rest after retract (s)",
        waits.get("after_retract_s"), "resin profile")
    add("Print settings", "support_strategy", "Support strategy", intent.get("support_strategy"),
        "operator intake / quality policy")
    add("Print settings", "orientation", "Orientation transform", oriented,
        "Encrust slice report")
    add("Geometry", "scale_source", "Scale source", intent.get("scale_source"), "intent")
    add("Geometry", "solidity", "Solid / hollow", intent.get("solidity"), "operator intake")
    add("Geometry", "hollow_wall_mm", "Hollow wall (mm)", intent.get("wall_mm"), "operator intake")
    add("Geometry", "drains", "Drain strategy", intent.get("drains"), "operator intake")
    add("Geometry", "copies", "Copies", intent.get("copies"), "operator intake")
    add("Geometry", "use", "Intended use", intent.get("use"), "operator intake")
    add("Geometry", "priority", "Priority", intent.get("priority"), "operator intake")
    add("Geometry", "notes", "Operator notes", intent.get("notes"), "operator intake")
    add("Geometry", "orientation_preference", "Orientation preference",
        intent.get("orientation"), "operator intake")
    add("Resin", "resin", "Resin profile label", intent.get("resin"),
        "operator selection")
    add("Resin", "resin_profile", "Resin profile path", str(profile_path) if profile_path else None,
        "selected profile")
    add("Resin", "resin_profile_sha256", "Resin profile SHA-256",
        sha256_file(profile_path) if profile_path and profile_path.is_file() else None,
        "profile file")
    add("Resin", "resin_brand", "Brand", resin_meta.get("brand"), "operator intake")
    add("Resin", "resin_type", "Type", resin_meta.get("type"), "operator intake")
    add("Resin", "resin_color", "Colour", resin_meta.get("color"), "operator intake")
    add("Resin", "resin_lot", "Bottle lot", resin_meta.get("lot"), "operator intake")
    add("Resin", "resin_opened", "Opened", resin_meta.get("opened"), "operator intake")
    add("Resin", "resin_expiry", "Expiry", resin_meta.get("expiry"), "operator intake")
    add("Resin", "calibration_status", "Calibration state", intent.get("calibration_status"),
        "operator intake")
    add("Validation", "fit", "Plate fit", fit, "Encrust slice report")
    add("Validation", "layers", "Layer count", slicing.get("layers"), "Encrust slice report")
    add("Validation", "supports_standing", "Support contacts", supports.get("standing"),
        "Encrust slice report")
    add("Validation", "support_no_ground", "No-ground contacts", supports.get("no_room_for"),
        "Encrust slice report")
    add("Validation", "islands", "Islands", cured.get("islands"), "Encrust slice report")
    add("Validation", "suction_cups", "Suction cups", cured.get("suction_cups"),
        "Encrust slice report")
    add("Validation", "uvtools_issues", "UVtools issues", uv.get("issues"), "UVtools exact artifact")
    add("Artifact", "slice_sha256", "Slice SHA-256", job.get("slice_sha256"), "ledger")
    add("Artifact", "job_status", "Job status", job.get("status"), "ledger")
    add("Artifact", "job_outcome", "Job outcome", job.get("outcome"), "ledger")
    add("Quality", "quality_policy", "Quality policy",
        (intent.get("quality_policy") or {}).get("name") or "first-pass-minimum-artifact",
        "hard policy")
    add("Scale", "measurement_sha256", "Reference measurement SHA-256",
        measurement.get("sha256"), "measurement JSON")

    unknown = [f for f in fields if f["value"] == UNKNOWN or f["value"] is None]
    return {
        "schema": 1,
        "job_id": job_id,
        "generated_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).isoformat(timespec="seconds"),
        "fields": fields,
        "unknown": [f["key"] for f in unknown],
        "profile_path": str(profile_path) if profile_path else None,
        "slice_sha256": job.get("slice_sha256"),
        "physical_validation": "NOT PERFORMED — offline file review only",
    }


def _display(value: Any) -> str:
    if value == UNKNOWN or value is None:
        return "**UNKNOWN — confirm**"
    if isinstance(value, (dict, list)):
        return f"`{json.dumps(value, sort_keys=True)}`"
    return str(value)


def settings_markdown(settings: dict[str, Any]) -> str:
    lines = [
        f"# Suggested print settings — `{settings['job_id']}`",
        "",
        "> **HUMAN SIGN-OFF REQUIRED.** These are the exact suggested values known to the job. "
        "Confirm every field against the printer, resin bottle and slicer before USB export. "
        "`UNKNOWN` means do not print until the value is supplied or explicitly accepted.",
        "",
        "| Group | Field | Suggested value | Source |",
        "|---|---|---|---|",
    ]
    for field in settings["fields"]:
        lines.append(
            f"| {field['group']} | {field['label']} | {_display(field['value'])} | "
            f"{field['source']} |"
        )
    lines += [
        "",
        "## Sign-off",
        "",
        "- Operator: ______________________________",
        "- Date/time: _____________________________",
        "- Tweaks made before print: ____________________________________________________________",
        "- Unknown fields explicitly accepted: "
        + (", ".join(settings["unknown"]) if settings["unknown"] else "none"),
        "- I understand this is an offline file review; physical validation is not performed.",
        "",
        f"Settings SHA-256: `{settings_sha256(settings)}`",
        "",
    ]
    return "\n".join(lines)


def settings_sha256(settings: dict[str, Any]) -> str:
    payload = json.dumps(
        {k: v for k, v in settings.items() if k != "generated_at"},
        sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    import hashlib
    return hashlib.sha256(payload).hexdigest()


def write_settings(job_id: str, *, db: Path, agent_root: Path,
                   out_dir: Path | None = None) -> dict[str, Any]:
    settings = build_settings(job_id, db=db, agent_root=agent_root)
    out_dir = out_dir or (agent_root / "workspace/jobs" / job_id / "report")
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "print-settings.json"
    md_path = out_dir / "print-settings.md"
    json_path.write_text(json.dumps(settings, indent=2, sort_keys=True), encoding="utf-8")
    md_path.write_text(settings_markdown(settings), encoding="utf-8")
    return {
        "settings": settings,
        "print_settings_json": str(json_path.resolve()),
        "print_settings_md": str(md_path.resolve()),
        "settings_sha256": settings_sha256(settings),
        "unknown": settings["unknown"],
    }
