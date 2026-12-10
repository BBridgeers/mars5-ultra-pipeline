def _signoff_html(job_id: str) -> str:
    import json
    job_json = json.dumps(job_id)
    return """
  <section class="card" id="signoff" style="margin-top:18px">
    <h2>Final human sign-off</h2>
    <p class="sub">Read <a href="print-settings.md">print-settings.md</a> first. This page is an
    offline file review; USB export is refused until the exact job and slice hash are signed off.</p>
    <label>Operator
      <input id="soOperator" placeholder="Your name">
    </label>
    <label class="check"><input id="soAck" type="checkbox"> I reviewed the exact settings and accept the offline-only boundary.</label>
    <label class="check"><input id="soUnknown" type="checkbox"> I checked and accept any UNKNOWN settings.</label>
    <label>Tweaks made before print
      <input id="soTweaks" placeholder="Optional manual changes">
    </label>
    <button id="soBtn" type="button">Sign off</button>
    <label>USB destination
      <input id="soUsbDest" placeholder="e.g. D:\\ or /Volumes/USB">
    </label>
    <button id="soUsbBtn" type="button">Export USB</button>
    <pre id="soOut" style="max-height:180px;overflow:auto;white-space:pre-wrap;font-size:11px"></pre>
  </section>
  <script>
  const MARS5_JOB = __JOB__;
  const MARS5_API = "http://127.0.0.1:8765";
  async function mars5Post(path, payload) {
    const response = await fetch(MARS5_API + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    document.getElementById("soOut").textContent = `${data.stdout || ""}\\n${data.stderr || ""}`.trim();
    if (!response.ok || (data.exit_code !== undefined && data.exit_code !== 0)) {
      throw new Error(data.stderr || data.error || "request refused");
    }
    return data;
  }
  document.getElementById("soBtn").addEventListener("click", async () => {
    try {
      const operator = document.getElementById("soOperator").value.trim();
      if (!operator) throw new Error("Enter the operator name.");
      if (!document.getElementById("soAck").checked) throw new Error("Acknowledge the offline-only boundary.");
      await mars5Post("/api/job/signoff", {
        job_id: MARS5_JOB, operator, ack: true,
        accept_unknown: document.getElementById("soUnknown").checked,
        tweaks: document.getElementById("soTweaks").value.trim(),
      });
      document.getElementById("soOut").textContent += "\\nSigned off.";
    } catch (error) { document.getElementById("soOut").textContent = error.message; }
  });
  document.getElementById("soUsbBtn").addEventListener("click", async () => {
    try {
      const dest = document.getElementById("soUsbDest").value.trim();
      if (!dest) throw new Error("Enter the USB mount directory.");
      await mars5Post("/api/job/usb", { job_id: MARS5_JOB, dest });
      document.getElementById("soOut").textContent += "\\nUSB export complete.";
    } catch (error) { document.getElementById("soOut").textContent = error.message; }
  });
  </script>
""".replace("__JOB__", job_json)
