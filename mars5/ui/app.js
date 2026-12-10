"use strict";

const $ = (id) => document.getElementById(id);
const fileInput = $("file");
const drop = $("drop");
const form = $("intake");
const state = { file: null, resins: [], selected: null };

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

function showError(message) {
  const el = $("formError");
  el.textContent = message;
  el.classList.toggle("hidden", !message);
}

function collectFields() {
  const data = new FormData(form);
  const fields = {};
  for (const [key, value] of data.entries()) {
    if (key !== "file") fields[key] = value;
  }
  fields.physical_ack = Boolean(form.elements.physical_ack.checked);
  fields.measurement_ack = Boolean(form.elements.measurement_ack.checked);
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
    $("command").value = result.command || "No runner command yet — complete the image-to-3D stage before mesh processing.";
    const warnings = $("warnings");
    warnings.textContent = "";
    for (const warning of result.warnings || []) {
      const li = document.createElement("li"); li.textContent = warning; warnings.appendChild(li);
    }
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
$("resinSearch").addEventListener("input", (event) => renderResins(event.target.value));
$("resinSearch").addEventListener("focus", () => { if (!state.selected) renderResins($("resinSearch").value); });
$("clearResin").addEventListener("click", clearResin);
$("reset").addEventListener("click", () => {
  form.reset();
  setFile(null);
  clearResin();
  showError("");
  $("result").classList.add("hidden");
  $("warnings").textContent = "";
});
$("copy").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText($("command").value); $("copy").textContent = "Copied"; }
  catch { $("copy").textContent = "Select and copy"; }
});
form.addEventListener("submit", submit);
loadResins();
setFile(null);
