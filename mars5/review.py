"""Generate a self-contained 3D review page and print handoff for one job.

The page has no external dependencies: the mesh is embedded as JSON and drawn on a canvas with
a small painter's-algorithm renderer. It is a review aid, not a physical validation. The handoff
sheet repeats the evidence in text/JSON so a print operator can read it without opening a browser.
"""

from __future__ import annotations

import html
import json
import math
import re
import tempfile
from pathlib import Path
from typing import Any

from .artifacts import sha256_file
from .ledger import Mars5Ledger
from .settings import write_settings
from .signoff_page import _signoff_html

MAX_REVIEW_FACES = 12000


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _latest(paths: list[Path], pattern: str) -> Path | None:
    candidates = [p for p in paths if p.match(pattern) and p.is_file()]
    return max(candidates, key=lambda p: p.stat().st_mtime) if candidates else None


def _parse_issues(text: str) -> int | None:
    matches = re.findall(r"Issues:\s*(\d+)", text or "", flags=re.IGNORECASE)
    return int(matches[-1]) if matches else None


def _load_slice_data(root: Path, run_report: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    attempts = run_report.get("attempts") or []
    if attempts:
        last = attempts[-1]
        summary = last.get("slice_summary") or {}
        return summary, last.get("slice_sha256")
    candidates = sorted((root / "report").glob("*slice*.json"),
                        key=lambda p: p.stat().st_mtime, reverse=True)
    for path in candidates:
        data = _read_json(path)
        nested = data.get("slice") or {}
        if isinstance(nested, dict) and isinstance(nested.get("json"), dict):
            return nested["json"], nested.get("sha256")
        if data.get("cured") or data.get("fit"):
            return data, data.get("slice_sha256")
    return {}, None


def _load_uvtools(root: Path, run_report: dict[str, Any]) -> dict[str, Any]:
    attempts = run_report.get("attempts") or []
    if attempts and attempts[-1].get("uvtools"):
        return attempts[-1]["uvtools"]
    path = _latest(list((root / "report").glob("*uvtools*.txt")), "*")
    if path:
        text = path.read_text(encoding="utf-8", errors="replace")
        return {"issues": _parse_issues(text), "report": str(path),
                "seconds": None, "timeout": "TIMEOUT" in text.upper()}
    return {}


def _latest_mesh(root: Path) -> Path | None:
    repaired = [p for p in (root / "repaired").glob("*.stl") if p.is_file()]
    if repaired:
        # Prefer the base repair over the offset inspection copy.
        base = [p for p in repaired if ".bed." not in p.name]
        return max(base or repaired, key=lambda p: p.stat().st_mtime)
    sources = [p for p in (root / "source").glob("*") if p.suffix.lower() in
               {".stl", ".obj", ".ply", ".glb", ".gltf", ".3mf"}]
    return max(sources, key=lambda p: p.stat().st_mtime) if sources else None


def _mesh_payload(path: Path) -> dict[str, Any]:
    import trimesh
    loaded = trimesh.load(str(path), force="mesh")
    if isinstance(loaded, trimesh.Scene):
        loaded = loaded.to_mesh()
    original_faces = len(loaded.faces)
    vertices = loaded.vertices.astype(float)
    faces = loaded.faces.astype(int)

    if len(faces) > MAX_REVIEW_FACES:
        decimated = None
        try:
            import pymeshlab as pml
            with tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / "in.stl"
                dst = Path(tmp) / "out.stl"
                loaded.export(src)
                ms = pml.MeshSet()
                ms.load_new_mesh(str(src))
                ms.apply_filter("meshing_decimation_quadric_edge_collapse",
                                targetfacenum=MAX_REVIEW_FACES,
                                preserveboundary=True, preservenormal=True)
                ms.save_current_mesh(str(dst))
                decimated = trimesh.load(str(dst), force="mesh")
        except Exception:
            decimated = None
        if decimated is not None and len(decimated.faces) > 0:
            vertices = decimated.vertices.astype(float)
            faces = decimated.faces.astype(int)
        else:
            step = max(1, math.ceil(len(faces) / MAX_REVIEW_FACES))
            faces = faces[::step]

    center = (vertices.min(axis=0) + vertices.max(axis=0)) / 2.0
    extents = (vertices.max(axis=0) - vertices.min(axis=0)).astype(float)
    longest = float(max(extents)) or 1.0
    normalized = (vertices - center) / longest
    return {
        "name": path.name,
        "source_path": str(path.resolve()),
        "source_sha256": sha256_file(path),
        "extents_mm": [round(float(x), 3) for x in extents],
        "faces_original": original_faces,
        "faces": faces.round().astype(int).tolist(),
        "vertices": normalized.round(5).tolist(),
        "note": ("decimated for review" if original_faces != len(faces)
                 else "full mesh"),
    }


def collect_evidence(job_id: str, db: Path, agent_root: Path) -> dict[str, Any]:
    ledger = Mars5Ledger(db)
    job = ledger.job(job_id)
    events = ledger.events(job_id)
    approvals = ledger.approvals(job_id)
    ledger.close()

    root = agent_root / "workspace/jobs" / job_id
    intent = _read_json(root / "report" / "intent.json")
    if not intent:
        try:
            intent = json.loads(job.get("intent_json") or "{}")
        except json.JSONDecodeError:
            intent = {}
    run_report = _read_json(root / "report" / "run-report.json")
    slice_data, slice_sha = _load_slice_data(root, run_report)
    uvtools = _load_uvtools(root, run_report)
    mesh_path = _latest_mesh(root)
    mesh_report_path = _latest(list((root / "report").glob("*mesh*.json")), "*")
    mesh_report = _read_json(mesh_report_path) if mesh_report_path else {}
    approvals_present = bool(approvals)
    classification = run_report.get("classification") or {}
    actions = classification.get("actions") or run_report.get("actions") or []
    if not actions:
        actions = [{"failure_class": "review_item", "message": item}
                   for item in run_report.get("human_review", [])]

    fit = slice_data.get("fit") or run_report.get("fit") or {}
    cured = slice_data.get("cured") or {}
    supports = slice_data.get("supports") or {}
    slicing = slice_data.get("slicing") or {}
    oriented = slice_data.get("oriented") or {}
    if not actions:
        # Older jobs predate run-report.json; surface the same human-review items the runner
        # would classify so the handoff cannot say “no actions” while no-ground supports exist.
        no_ground = int(supports.get("no_room_for") or 0)
        if no_ground:
            actions.append({
                "failure_class": "no_ground_supports",
                "message": f"{no_ground} support contact(s) have no ground.",
                "operator_action": "Add a support base/raft or reorient; inspect the flagged contacts.",
            })
        if int(cured.get("islands") or 0) > 0:
            actions.append({
                "failure_class": "islands",
                "message": f"{cured.get('islands')} island(s) reported.",
                "operator_action": "Re-slice with additional supports or change orientation.",
            })
        if int(cured.get("suction_cups") or 0) > 0:
            actions.append({
                "failure_class": "suction_cups",
                "message": f"{cured.get('suction_cups')} suction cup(s) reported.",
                "operator_action": "Reorient or add venting/drainage.",
            })
        if int((uvtools or {}).get("issues") or 0) > 0:
            actions.append({
                "failure_class": "uvtools_issues",
                "message": f"UVtools found {uvtools.get('issues')} issue(s).",
                "operator_action": "Re-slice with the indicated fix or inspect the exact layers.",
            })
    printer = intent.get("printer") or "Elegoo Mars 5 Ultra"
    scale_source = intent.get("scale_source") or "not recorded"
    resin = intent.get("resin") or intent.get("resin_id") or "not recorded"
    measurement = intent.get("measurement") or {}
    quality_policy = intent.get("quality_policy") or {}
    support_strategy = intent.get("support_strategy") or "auto"
    status = job.get("status")
    outcome = job.get("outcome")
    if not outcome:
        outcome = run_report.get("status")

    return {
        "schema": 1,
        "job_id": job_id,
        "object": intent.get("object") or job_id,
        "operator": job.get("operator"),
        "created_at": job.get("created_at"),
        "status": status,
        "outcome": outcome,
        "printer": printer,
        "resin": resin,
        "scale_source": scale_source,
        "measurement": measurement,
        "measurement_sha256": measurement.get("sha256") if isinstance(measurement, dict) else None,
        "quality_policy": quality_policy,
        "support_strategy": support_strategy,
        "source_sha256": job.get("image_sha256"),
        "model_path": str(mesh_path.resolve()) if mesh_path else None,
        "model_sha256": sha256_file(mesh_path) if mesh_path else None,
        "mesh_report": str(mesh_report_path.resolve()) if mesh_report_path else None,
        "mesh": {k: mesh_report.get(k) for k in
                 ("face_count", "vertex_count", "watertight", "shells",
                  "boundary_edges", "holes", "nonmanifold_edges", "volume",
                  "extents", "warnings") if k in mesh_report},
        "orientation": oriented,
        "fit": fit,
        "slicing": slicing,
        "cured": cured,
        "supports": supports,
        "slice_sha256": slice_sha or job.get("slice_sha256"),
        "slice_path": (run_report.get("attempts") or [{}])[-1].get("slice_path"),
        "uvtools": uvtools,
        "actions": actions,
        "approvals_present": approvals_present,
        "approval_count": len(approvals),
        "events": events,
        "not_physically_validated": True,
        "physical_validation": "NOT PERFORMED — offline file review only",
        "review_generated_at": None,
    }


def _evidence_rows(ev: dict[str, Any]) -> list[tuple[str, str]]:
    fit = ev.get("fit") or {}
    cured = ev.get("cured") or {}
    supports = ev.get("supports") or {}
    slicing = ev.get("slicing") or {}
    uv = ev.get("uvtools") or {}
    rows = [
        ("Job", ev.get("job_id")),
        ("Object", ev.get("object")),
        ("Operator", ev.get("operator")),
        ("Status", ev.get("status")),
        ("Outcome", ev.get("outcome")),
        ("Printer", ev.get("printer")),
        ("Resin profile", ev.get("resin")),
        ("Support strategy", str(ev.get("support_strategy") or "auto")),
        ("Quality policy", str((ev.get("quality_policy") or {}).get("name") or "first-pass-minimum-artifact")),
        ("Scale source", ev.get("scale_source")),
        ("Measurement SHA-256", ev.get("measurement_sha256")),
        ("Measured dimensions", "; ".join(
            f"{d.get('name')}={d.get('mm')} mm"
            for d in ((ev.get("measurement") or {}).get("dimensions") or [])
        ) or "none"),
        ("Orientation", (", ".join(str(x) for x in (ev.get("orientation") or {}).get("rotate_deg", []))
                         if (ev.get("orientation") or {}).get("rotate_deg") else "not recorded")),
        ("Overhang area", str((ev.get("orientation") or {}).get("overhang_mm2", "not recorded"))),
        ("Source SHA-256", ev.get("source_sha256")),
        ("Model SHA-256", ev.get("model_sha256")),
        ("Slice SHA-256", ev.get("slice_sha256")),
        ("Plate fit", "PASS" if fit.get("fits") else "FAIL / NOT PROVEN"),
        ("Layers", str(slicing.get("layers", "not recorded"))),
        ("Support contacts", str(supports.get("standing", "not recorded"))),
        ("No-ground contacts", str(supports.get("no_room_for", "not recorded"))),
        ("Islands", str(cured.get("islands", "not recorded"))),
        ("Suction cups", str(cured.get("suction_cups", "not recorded"))),
        ("UVtools issues", str(uv.get("issues", "not recorded"))),
        ("Approvals", "PRESENT" if ev.get("approvals_present") else "none"),
        ("Physical validation", ev.get("physical_validation")),
    ]
    return [(str(k), "" if v is None else str(v)) for k, v in rows]


def _action_rows(ev: dict[str, Any]) -> list[tuple[str, str, str]]:
    rows = []
    for action in ev.get("actions") or []:
        rows.append((
            str(action.get("failure_class", "item")),
            str(action.get("message", "")),
            str(action.get("operator_action") or action.get("severity") or ""),
        ))
    return rows


def _html_page(ev: dict[str, Any], mesh: dict[str, Any] | None,
               evidence_rows: list[tuple[str, str]],
               action_rows: list[tuple[str, str, str]]) -> str:
    model_json = json.dumps(mesh, separators=(",", ":")).replace("</", "<\\/") if mesh else "null"
    evidence_html = "\n".join(
        f"<tr><th>{html.escape(k)}</th><td>{html.escape(v)}</td></tr>"
        for k, v in evidence_rows
    )
    if action_rows:
        actions_html = "\n".join(
            f"<tr><td><code>{html.escape(a)}</code></td><td>{html.escape(b)}</td>"
            f"<td>{html.escape(c)}</td></tr>"
            for a, b, c in action_rows
        )
        actions_section = f"""
        <section class="card">
          <h2>Open actions</h2>
          <table class="actions"><thead><tr><th>Class</th><th>Finding</th><th>Operator action</th></tr></thead>
          <tbody>{actions_html}</tbody></table>
        </section>"""
    else:
        actions_section = """
        <section class="card"><h2>Open actions</h2>
        <p class="ok">No blocking action recorded in the latest run report.</p></section>"""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Review — {html.escape(str(ev.get('object') or ev.get('job_id')))}</title>
<style>
  :root {{ --ink:#18202b; --muted:#5d6875; --line:#d9d3c7; --paper:#faf7f0;
           --card:#fffdf8; --accent:#8c4f2f; --danger:#9b2c2c; --ok:#256b4b; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--paper); color:var(--ink);
          font:15px/1.5 Georgia, 'Times New Roman', serif; }}
  main {{ max-width:1100px; margin:0 auto; padding:28px 20px 60px; }}
  h1 {{ font-size:30px; margin:0 0 4px; letter-spacing:-0.02em; }}
  h2 {{ font-size:19px; margin:0 0 12px; }}
  .sub {{ color:var(--muted); margin:0 0 18px; }}
  .banner {{ background:#fff3e6; border:1px solid #d9a56b; color:#6b351c;
             padding:12px 14px; border-radius:8px; margin:16px 0 20px; font-weight:bold; }}
  .grid {{ display:grid; grid-template-columns: minmax(0,1.2fr) minmax(0,0.8fr); gap:18px; }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:10px;
           padding:16px; box-shadow:0 6px 18px rgba(40,30,20,.05); }}
  #view {{ width:100%; height:520px; display:block; border-radius:8px; background:#111820;
           cursor:grab; touch-action:none; }}
  #view:active {{ cursor:grabbing; }}
  .viewbar {{ display:flex; gap:10px; align-items:center; justify-content:space-between;
              margin-top:10px; color:var(--muted); font-size:13px; }}
  button {{ background:var(--ink); color:#fff; border:0; border-radius:6px;
            padding:7px 11px; cursor:pointer; font:inherit; }}
  table {{ width:100%; border-collapse:collapse; font-size:14px; }}
  th, td {{ border-bottom:1px solid var(--line); padding:7px 8px; vertical-align:top; text-align:left; }}
  th {{ color:var(--muted); font-weight:normal; width:38%; }}
  .actions th:first-child, .actions td:first-child {{ width:24%; }}
  code {{ font:12px/1.4 Consolas, monospace; background:#f1ece2; padding:1px 4px; border-radius:4px; }}
  .ok {{ color:var(--ok); }}
  .danger {{ color:var(--danger); font-weight:bold; }}
  .checklist label {{ display:block; margin:8px 0; }}
  .checklist input {{ margin-right:8px; }}
  @media (max-width:800px) {{ .grid {{ grid-template-columns:1fr; }} #view {{ height:360px; }} }}
</style>
</head>
<body>
<main>
  <h1>{html.escape(str(ev.get('object') or 'Print job review'))}</h1>
  <p class="sub">Job <code>{html.escape(str(ev.get('job_id')))}</code> · {html.escape(str(ev.get('status')))} · {html.escape(str(ev.get('outcome')))}</p>
  <div class="banner">NOT PHYSICALLY VALIDATED. This page reviews an offline file only. A physical print, resin calibration and operator acceptance are still required.</div>
  <div class="grid">
    <section class="card">
      <h2>Rotatable model</h2>
      <canvas id="view" aria-label="Rotatable 3D model review"></canvas>
      <div class="viewbar"><span id="meshinfo"></span><button id="reset" type="button">Reset view</button></div>
    </section>
    <section class="card">
      <h2>Evidence</h2>
      <table>{evidence_html}</table>
    </section>
  </div>
  {actions_section}
  {_signoff_html(str(ev.get('job_id')))}
  <section class="card" style="margin-top:18px">
    <h2>Print handoff checks</h2>
    <div class="checklist">
      <label><input type="checkbox"> Scale/source confirmed by operator</label>
      <label><input type="checkbox"> Orientation and supports reviewed in the viewer</label>
      <label><input type="checkbox"> UVtools Issues: 0 on the exact slice</label>
      <label><input type="checkbox"> Resin profile calibrated for this resin</label>
      <label><input type="checkbox"> Physical print accepted by operator</label>
    </div>
    <p class="danger">Do not treat the validated status as a physical print result.</p>
  </section>
</main>
<script>
const MODEL = {model_json};
const canvas = document.getElementById('view');
const ctx = canvas.getContext('2d');
let rotX = -0.35, rotY = 0.65, zoom = 1.0, dragging = false, lastX = 0, lastY = 0;
function resize() {{
  const dpr = window.devicePixelRatio || 1;
  const r = canvas.getBoundingClientRect();
  canvas.width = Math.max(1, Math.round(r.width * dpr));
  canvas.height = Math.max(1, Math.round(r.height * dpr));
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}}
function project(v) {{
  let x = v[0], y = v[1], z = v[2];
  const cy = Math.cos(rotY), sy = Math.sin(rotY);
  let x1 = x * cy + z * sy;
  let z1 = -x * sy + z * cy;
  const cx = Math.cos(rotX), sx = Math.sin(rotX);
  let y1 = y * cx - z1 * sx;
  let z2 = y * sx + z1 * cx;
  const d = 3.4, f = 8.0 * zoom * Math.min(canvas.clientWidth, canvas.clientHeight) / d;
  const p = f / (z2 + d);
  return [canvas.clientWidth / 2 + x1 * p, canvas.clientHeight / 2 - y1 * p, z2];
}}
function draw() {{
  if (!MODEL || !MODEL.faces) {{
    ctx.fillStyle = '#c9d3dc'; ctx.font = '16px sans-serif';
    ctx.fillText('No mesh file available for review', 24, 40); return;
  }}
  ctx.clearRect(0, 0, canvas.clientWidth, canvas.clientHeight);
  const verts = MODEL.vertices.map(project);
  const faces = MODEL.faces.map((f, i) => ({{
    i, f, z: (verts[f[0]][2] + verts[f[1]][2] + verts[f[2]][2]) / 3
  }})).sort((a, b) => a.z - b.z);
  for (const face of faces) {{
    const [a, b, c] = face.f.map(i => verts[i]);
    const depth = Math.max(0, Math.min(1, (face.z + 1.2) / 2.4));
    const shade = Math.round(90 + 120 * depth);
    ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.lineTo(c[0], c[1]);
    ctx.closePath(); ctx.fillStyle = `rgb(${{shade}},${{Math.round(shade * 0.82)}},${{Math.round(shade * 0.62)}})`; ctx.fill();
    ctx.strokeStyle = 'rgba(20,24,30,.16)'; ctx.lineWidth = 0.35; ctx.stroke();
  }}
}}
function frame() {{ draw(); requestAnimationFrame(frame); }}
canvas.addEventListener('pointerdown', e => {{ dragging = true; lastX = e.clientX; lastY = e.clientY; canvas.setPointerCapture(e.pointerId); }});
canvas.addEventListener('pointermove', e => {{
  if (!dragging) return;
  rotY += (e.clientX - lastX) * 0.008; rotX += (e.clientY - lastY) * 0.008;
  lastX = e.clientX; lastY = e.clientY;
}});
canvas.addEventListener('pointerup', () => {{ dragging = false; }});
canvas.addEventListener('wheel', e => {{ e.preventDefault(); zoom = Math.max(0.4, Math.min(2.5, zoom * (e.deltaY > 0 ? 0.92 : 1.08))); }}, {{ passive: false }});
document.getElementById('reset').addEventListener('click', () => {{ rotX = -0.35; rotY = 0.65; zoom = 1; }});
window.addEventListener('resize', resize);
resize();
if (MODEL) document.getElementById('meshinfo').textContent = `${{MODEL.extents_mm.map(x => x.toFixed(1)).join(' × ')}} mm · ${{MODEL.faces.length}} review faces · ${{MODEL.note}}`;
frame();
</script>
</body>
</html>"""


def build_review(job_id: str, *, db: Path, agent_root: Path,
                 out_dir: Path | None = None) -> dict[str, Any]:
    ev = collect_evidence(job_id, db, agent_root)
    root = agent_root / "workspace/jobs" / job_id
    out_dir = out_dir or (root / "report")
    out_dir.mkdir(parents=True, exist_ok=True)
    model = _mesh_payload(Path(ev["model_path"])) if ev.get("model_path") else None
    ev["mesh"] = ev.get("mesh") or {}
    ev["review_generated_at"] = __import__("datetime").datetime.now(
        __import__("datetime").timezone.utc).isoformat(timespec="seconds")
    evidence_rows = _evidence_rows(ev)
    action_rows = _action_rows(ev)
    page = _html_page(ev, model, evidence_rows, action_rows)

    review_path = out_dir / "review.html"
    review_path.write_text(page, encoding="utf-8")
    handoff_json_path = out_dir / "handoff.json"
    handoff_json_path.write_text(json.dumps(ev, indent=2, sort_keys=True), encoding="utf-8")

    lines = [
        f"# Print handoff — {ev.get('object') or job_id}",
        "",
        f"- **Job:** `{job_id}`",
        f"- **Status:** `{ev.get('status')}` / `{ev.get('outcome')}`",
        f"- **Physical validation:** **{ev.get('physical_validation')}**",
        f"- **Printer:** {ev.get('printer')}",
        f"- **Resin:** {ev.get('resin')}",
        f"- **Scale source:** {ev.get('scale_source')}",
        f"- **Source SHA-256:** `{ev.get('source_sha256')}`",
        f"- **Model SHA-256:** `{ev.get('model_sha256')}`",
        f"- **Slice SHA-256:** `{ev.get('slice_sha256')}`",
        "",
        "## Evidence",
        "",
    ]
    for key, value in evidence_rows:
        lines.append(f"- **{key}:** {value}")
    lines += ["", "## Open actions", ""]
    if action_rows:
        for cls, msg, act in action_rows:
            lines.append(f"- `{cls}` — {msg}" + (f" → {act}" if act else ""))
    else:
        lines.append("- No blocking action recorded in the latest run report.")
    lines += [
        "",
        "## Operator checks",
        "",
        "- [ ] Scale/source confirmed",
        "- [ ] Orientation and supports reviewed in `review.html`",
        "- [ ] UVtools Issues: 0 on the exact slice",
        "- [ ] Resin profile calibrated for this resin",
        "- [ ] Physical print accepted by operator",
        "",
        "> This handoff is an offline file review. It is not a physical print result.",
        "",
    ]
    handoff_md_path = out_dir / "handoff.md"
    handoff_md_path.write_text("\n".join(lines), encoding="utf-8")

    settings_result = write_settings(job_id, db=db, agent_root=agent_root,
                                     out_dir=out_dir)
    return {
        "job_id": job_id,
        "review_html": str(review_path),
        "handoff_md": str(handoff_md_path),
        "handoff_json": str(handoff_json_path),
        "print_settings_md": settings_result["print_settings_md"],
        "settings_sha256": settings_result["settings_sha256"],
        "unknown_settings": settings_result["unknown"],
        "review_bytes": review_path.stat().st_size,
        "mesh_faces": len(model["faces"]) if model else 0,
        "not_physically_validated": True,
    }
