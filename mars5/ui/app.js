"use strict";

const $ = (id) => document.getElementById(id);
const fileInput = $("file");
const drop = $("drop");
const form = $("intake");
const state = { file: null, resins: [], selected: null, measure: { image: null, url: null, points: [] }, requestId: null, stage: null, poll: null };

function stageFor(name) {
  const ext = (name.split(".").pop() || "").toLowerCase();
  if (["jpg", "jpeg", "png", "webp", "bmp", "tif", "tiff"].includes(ext)) return "image";
  if (["stl", "obj", "ply", "glb", "gltf", "3mf"].includes(ext)) return "mesh";
  if (["goo", "ctb"].includes(ext)) return "sliced";
  return "unsupported";
}

function countStage(stage) {
  $("imageFields").classList.toggle("hidden", stage !== "image");
  $("meshFields").classList.toggle("hidden", stage !== "mesh");
  const note = $("stageNote");
  if (stage === "image") {
    note.textContent = "Starts at image → 3D. This release does not bundle an image generator; save the intake, generate a GLB with a free consented backend, then re-enter the mesh.";
  } else if (stage === "mesh") {
    note.textContent = "Starts at the mesh gate: repair/scale → plate fit → supports/slice → UVtools. The runner will not contact the printer.";
  } else if (stage === "sliced") {
    note.textContent = "Recognized as an existing slice. This release records it for review/handoff but does not queue an existing .goo/.ctb through a new job.";
  } else {
    note.textContent = "Unsupported file type. Use an image, a mesh, or a .goo/.ctb.";
  }
  note.classList.toggle("hidden", !stage);
}

function setFile(file) {
  state.file = file || null;
  const stage = file ? stageFor(file.name) : "unsupported";
  if (stage === "image" && file) loadMeasureImage(file); else resetMeasure();
  $("fileInfo").classList.toggle("hidden", !file);
  if (file) {
    $("fileInfo").textContent = `${file.name} · ${(file.size / 1024 / 1024).toFixed(2)} MB · ${stage.toUpperCase()}`;
    $("dropTitle").textContent = "File selected";
    $("dropHint").textContent = "Drop another file or use Choose file to replace it.";
  } else {
    $("dropTitle").textContent = "Drop a file here";
    $("dropHint").textContent = "Image (JPG/PNG/WebP), mesh (STL/OBJ/PLY/GLB/GLTF/3MF), or slice (.goo/.ctb)";
  }
  if (!file) {
    $("stageNote").classList.add("hidden");
    $("fileInfo").classList.add("hidden");
    $("imageFields").classList.add("hidden");
    $("meshFields").classList.add("hidden");
    $("dropTitle").textContent = "Drop a file here";
    $("dropHint").textContent = "Image (JPG/PNG/WebP), mesh (STL/OBJ/PLY/GLB/GLTF/3MF), or slice (.goo/.ctb)";
    return;
  }
  countStage(stage);
}

function renderResins(query) {
  const q = (query || "").trim().toLowerCase();
  const terms = q.split(/\s+/).filter(Boolean);
  const rows = state.resins.filter(row => terms.every(t => row.search.includes(t))).slice(0, 45);
  const box = $("resinResults");
  box.textContent = "";
  if (!rows.length) {
    const empty = document.createElement("div");
    empty.className = "resin-row";
    empty.textContent = "No official rows match that search.";
    box.appendChild(empty);
    return;
  }
  for (const row of rows) {
    const el = document.createElement("div");
    el.className = "resin-row";
    el.tabIndex = 0;
    el.setAttribute("role", "option");
    const strong = document.createElement("strong");
    strong.textContent = `${row.type} — ${row.color}`;
    const small = document.createElement("small");
    small.textContent = `bottom ${row.bottom_exposure_range || "?"} s · normal ${row.normal_exposure_range || "?"} s · ${row.layer_height_mm || "?"} mm`;
    el.append(strong, small);
    const choose = () => selectResin(row.id);
    el.addEventListener("click", choose);
    el.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); choose(); } });
    box.appendChild(el);
  }
}

function selectResin(id) {
  state.selected = state.resins.find(row => row.id === id) || null;
  $("resinId").value = state.selected ? state.selected.id : "";
  if (!state.selected) return;
  $("resinLabel").textContent = `${state.selected.type} — ${state.selected.color}`;
  $("resinMeta").textContent = `Official row ${state.selected.id} · bottom ${state.selected.bottom_exposure_range || "?"} s · normal ${state.selected.normal_exposure_range || "?"} s · candidate profile, calibrate.`;
  $("resinSelected").classList.remove("hidden");
  $("resinResults").textContent = "";
  $("resinSearch").value = `${state.selected.type} ${state.selected.color}`;
}

function clearResin() {
  state.selected = null;
  $("resinId").value = "";
  $("resinSelected").classList.add("hidden");
  $("resinSearch").value = "";
  renderResins("");
  $("resinSearch").focus();
}

async function loadResins() {
  try {
    const response = await fetch("/api/resins");
    if (!response.ok) throw new Error(`resin list returned ${response.status}`);
    const data = await response.json();
    state.resins = data.rows || [];
    renderResins("");
  } catch (error) {
    $("resinResults").textContent = `Could not load the official resin table: ${error.message}`;
  }
}

function loadMeasureImage(file) {
  resetMeasure();
  const image = new Image();
  const url = URL.createObjectURL(file);
  state.measure.image = image;
  state.measure.url = url;
  image.onload = () => {
    const canvas = $("measureCanvas");
    canvas.width = image.naturalWidth;
    canvas.height = image.naturalHeight;
    drawMeasure();
  };
  image.src = url;
}

function resetMeasure() {
  if (state.measure.url) URL.revokeObjectURL(state.measure.url);
  state.measure = { image: null, url: null, points: [] };
  const canvas = $("measureCanvas");
  if (canvas) {
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);
  }
  if ($("measureReadout")) $("measureReadout").textContent = "No points selected.";
}

function drawMeasure() {
  const canvas = $("measureCanvas");
  const image = state.measure.image;
  if (!canvas || !image) return;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(image, 0, 0);
  const points = state.measure.points;
  const colors = ["#185aa8", "#185aa8", "#a43c28", "#a43c28"];
  for (let i = 0; i < points.length; i++) {
    const [x, y] = points[i];
    ctx.beginPath(); ctx.arc(x, y, 7, 0, Math.PI * 2); ctx.fillStyle = colors[i]; ctx.fill();
    ctx.fillStyle = "white"; ctx.font = "bold 18px sans-serif"; ctx.fillText(String(i + 1), x + 10, y - 10);
  }
  const pairs = [[0, 1], [2, 3]];
  for (const [a, b] of pairs) {
    if (points[a] && points[b]) {
      ctx.beginPath(); ctx.moveTo(points[a][0], points[a][1]); ctx.lineTo(points[b][0], points[b][1]);
      ctx.strokeStyle = a === 0 ? "#185aa8" : "#a43c28"; ctx.lineWidth = 5; ctx.stroke();
    }
  }
}

function updateMeasureReadout() {
  const points = state.measure.points;
  const known = Number(document.querySelector("input[name=reference_known_mm]").value || 0);
  if (points.length === 0) { $("measureReadout").textContent = "Click the two ends of the reference object."; return; }
  if (points.length === 1) { $("measureReadout").textContent = "Reference point 1 set; click point 2."; return; }
  if (points.length === 2) {
    const refPx = Math.hypot(points[1][0] - points[0][0], points[1][1] - points[0][1]);
    $("measureReadout").textContent = `Reference: ${refPx.toFixed(1)} px. Now click the two ends of the part.`;
    return;
  }
  if (points.length === 3) { $("measureReadout").textContent = "Part point 1 set; click point 2."; return; }
  const refPx = Math.hypot(points[1][0] - points[0][0], points[1][1] - points[0][1]);
  const objPx = Math.hypot(points[3][0] - points[2][0], points[3][1] - points[2][1]);
  if (known > 0 && refPx > 0) {
    const mm = (objPx / refPx) * known;
    $("measureReadout").textContent = `Reference ${refPx.toFixed(1)} px · part ${objPx.toFixed(1)} px · suggested ${mm.toFixed(2)} mm.`;
  } else {
    $("measureReadout").textContent = "All four points set. Enter the reference known length in mm.";
  }
}

function measureClick(event) {
  if (state.measure.points.length >= 4) return;
  const canvas = $("measureCanvas");
  if (!state.measure.image) return;
  const rect = canvas.getBoundingClientRect();
  const x = (event.clientX - rect.left) * (canvas.width / rect.width);
  const y = (event.clientY - rect.top) * (canvas.height / rect.height);
  state.measure.points.push([x, y]);
  drawMeasure();
  updateMeasureReadout();
}

function showError(message) {
  const el = $("formError");
  el.textContent = message;
  el.classList.toggle("hidden", !message);
}

async function startRun() {
  if (!state.requestId) return showError("Save the intake first.");
  $("runBtn").disabled = true;
  $("runBtn").textContent = "Starting…";
  try {
    const response = await fetch("/api/run", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ request_id: state.requestId }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
    $("runBtn").classList.add("hidden");
    pollRun();
  } catch (error) {
    showError(error.message);
    $("runBtn").disabled = false; $("runBtn").textContent = "Run pipeline";
  }
}

async function pollRun() {
  if (!state.requestId) return;
  try {
    const response = await fetch(`/api/run/${state.requestId}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
    const message = data.message || data.status || "working";
    $("runStatus").textContent = `${data.stage || ""} · ${data.status || ""} · ${message}`.trim();
    if (data.status === "complete") {
      $("postRun").classList.remove("hidden");
      $("runStatus").textContent = `Complete · job ${data.job_id || "unknown"} · review and sign off.`;
      $("postRunLog").textContent = data.log ? `log: ${data.log}` : "";
      return;
    }
    if (["failed", "needs_measurement", "needs_backend", "needs_consent", "not_supported"].includes(data.status)) {
      $("postRun").classList.add("hidden");
      $("runBtn").classList.remove("hidden");
      $("runBtn").disabled = false;
      $("runBtn").textContent = "Run pipeline";
      if (data.log) $("runStatus").textContent += ` · ${data.log}`;
      return;
    }
  } catch (error) {
    $("runStatus").textContent = `Status error: ${error.message}`;
  }
  state.poll = setTimeout(pollRun, 2000);
}

async function signOff() {
  if (!state.requestId) return showError("No saved intake.");
  const operator = $("signoffOperator").value.trim();
  if (!operator) return showError("Enter the sign-off operator name.");
  if (!$("signoffAck").checked) return showError("Acknowledge the offline-only sign-off.");
  try {
    const response = await fetch("/api/signoff", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        request_id: state.requestId, operator,
        ack: true, accept_unknown: $("acceptUnknown").checked,
        tweaks: $("signoffTweaks").value.trim(),
      }),
    });
    const data = await response.json();
    $("postRunLog").textContent = `${data.stdout || ""}\n${data.stderr || ""}`.trim();
    if (!response.ok || data.exit_code !== 0) throw new Error(data.stderr || data.error || "Sign-off refused");
    $("runStatus").textContent = "Signed off. USB export is now enabled.";
  } catch (error) { showError(error.message); }
}

async function exportUsb() {
  if (!state.requestId) return showError("No saved intake.");
  const dest = $("usbDest").value.trim();
  if (!dest) return showError("Enter the USB mount directory.");
  try {
    const response = await fetch("/api/usb", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ request_id: state.requestId, dest }),
    });
    const data = await response.json();
    $("postRunLog").textContent = `${data.stdout || ""}\n${data.stderr || ""}`.trim();
    if (!response.ok || data.exit_code !== 0) throw new Error(data.stderr || data.error || "USB export refused");
    $("runStatus").textContent = "USB export complete. Start the print on the touchscreen.";
  } catch (error) { showError(error.message); }
}

function collectFields() {
  const data = new FormData(form);
  const fields = {};
  for (const [key, value] of data.entries()) {
    if (key !== "file") fields[key] = value;
  }
  fields.physical_ack = Boolean(form.elements.physical_ack.checked);
  fields.measurement_ack = Boolean(form.elements.measurement_ack.checked);
  fields.measurement_points = state.measure.points;
  fields.copies = Number(fields.copies || 1);
  fields.assume_mm = Boolean(form.elements.assume_mm.checked);
  fields.scale_longest_mm = fields.scale_longest_mm ? Number(fields.scale_longest_mm) : null;
  fields.wall_mm = fields.wall_mm ? Number(fields.wall_mm) : null;
  return fields;
}

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1]);
    reader.onerror = () => reject(new Error("Could not read the file in the browser."));
    reader.readAsDataURL(file);
  });
}

async function submit(event) {
  event.preventDefault();
  showError("");
  if (!state.file) return showError("Drop or choose a source file first.");
  if (!state.selected) return showError("Select a resin from the official list.");
  if (!form.elements.physical_ack.checked) return showError("Acknowledge that this is not physically validated.");
  const stage = stageFor(state.file.name);
  if (stage === "unsupported") return showError("Unsupported file type.");
  if (state.file.size > 100 * 1024 * 1024) return showError("File is larger than the 100 MB intake limit.");
  const fields = collectFields();
  if (!fields.operator || !fields.object) return showError("Operator and object name are required.");
  if (stage === "image") {
    if (state.measure.points.length !== 4) return showError("Click both reference ends and both part ends on the image.");
    if (!fields.reference_known_mm) return showError("Enter the reference object's known length in mm.");
    if (!fields.measurement_ack) return showError("Acknowledge that the image scale comes from the reference measurement.");
  }
  fields.resin_brand = "Elegoo";
  fields.resin_type = state.selected.type;
  fields.resin_color = state.selected.color;
  fields.official_row = state.selected.id;
  if (stage === "mesh" && fields.scale_mode === "target_mm" && !fields.scale_longest_mm) {
    return showError("Enter the target longest side in millimetres.");
  }
  const button = $("submit");
  button.disabled = true; button.textContent = "Saving…";
  try {
    const dataBase64 = await fileToBase64(state.file);
    const response = await fetch("/api/intake", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename: state.file.name, data_base64: dataBase64, fields, resin_id: state.selected.id }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
    $("result").classList.remove("hidden");
    $("resultSummary").textContent = `${result.stage.toUpperCase()} intake saved · ${result.request_id}`;
    state.requestId = result.request_id;
    state.stage = result.stage;
    $("command").value = result.command || "No runner command yet — complete the image-to-3D stage before mesh processing.";
    const warnings = $("warnings");
    warnings.textContent = "";
    for (const warning of result.warnings || []) {
      const li = document.createElement("li"); li.textContent = warning; warnings.appendChild(li);
    }
    $("runPanel").classList.toggle("hidden", result.stage === "sliced");
    $("runStatus").textContent = result.stage === "image" && !result.measurement
      ? "Measurement missing — redo the reference points." : "Intake saved. Ready to run.";
    $("postRun").classList.add("hidden");
    $("runBtn").classList.remove("hidden");
    $("result").scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (error) {
    showError(error.message);
  } finally {
    button.disabled = false; button.textContent = "Save intake package";
  }
}

drop.addEventListener("click", () => fileInput.click());
drop.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); fileInput.click(); } });
$("choose").addEventListener("click", (event) => { event.stopPropagation(); fileInput.click(); });
fileInput.addEventListener("change", () => setFile(fileInput.files[0] || null));
for (const name of ["dragenter", "dragover"]) drop.addEventListener(name, (event) => { event.preventDefault(); drop.classList.add("over"); });
for (const name of ["dragleave", "drop"]) drop.addEventListener(name, (event) => { event.preventDefault(); drop.classList.remove("over"); });
drop.addEventListener("drop", (event) => setFile(event.dataTransfer.files[0] || null));
$("scaleMode").addEventListener("change", () => $("targetWrap").classList.toggle("hidden", $("scaleMode").value !== "target_mm"));
$("measureCanvas").addEventListener("click", measureClick);
$("measureReset").addEventListener("click", resetMeasure);
document.querySelector("input[name=reference_known_mm]").addEventListener("input", updateMeasureReadout);
$("runBtn").addEventListener("click", startRun);
$("signoffBtn").addEventListener("click", signOff);
$("usbBtn").addEventListener("click", exportUsb);
$("resinSearch").addEventListener("input", (event) => renderResins(event.target.value));
$("resinSearch").addEventListener("focus", () => { if (!state.selected) renderResins($("resinSearch").value); });
$("clearResin").addEventListener("click", clearResin);
$("reset").addEventListener("click", () => {
  form.reset();
  setFile(null);
  clearResin();
  showError("");
  $("result").classList.add("hidden");
  $("runPanel").classList.add("hidden");
  state.requestId = null;
  state.stage = null;
  if (state.poll) { clearTimeout(state.poll); state.poll = null; }
  $("warnings").textContent = "";
});
$("copy").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText($("command").value); $("copy").textContent = "Copied"; }
  catch { $("copy").textContent = "Select and copy"; }
});
form.addEventListener("submit", submit);
loadResins();
setFile(null);
