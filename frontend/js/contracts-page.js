/**
 * contracts-page.js
 *
 * Drives the standalone contracts.html page.
 * Same analysis logic as the modal (contracts.js) but renders inline
 * into page panels instead of a modal overlay.
 */

const CONTRACT_API = `${API_BASE}/api/contracts/analyze`;

let _selectedFile = null;

// ── Results nav unlock ────────────────────────────────────────────────────────
(function () {
  const link = document.getElementById("nav-results-link");
  if (link && sessionStorage.getItem("planningResults")) {
    link.classList.remove("disabled");
  }
})();

// ── File selection ────────────────────────────────────────────────────────────

function dragOver(evt) {
  evt.preventDefault();
  document.getElementById("contract-drop-zone").classList.add("drag-over");
}

function dragLeave() {
  document.getElementById("contract-drop-zone").classList.remove("drag-over");
}

function dropFile(evt) {
  evt.preventDefault();
  dragLeave();
  const file = evt.dataTransfer?.files?.[0];
  if (file) _setFile(file);
}

function fileSelected(evt) {
  const file = evt.target.files?.[0];
  if (file) _setFile(file);
}

function _setFile(file) {
  if (!file.name.toLowerCase().endsWith(".pdf") && file.type !== "application/pdf") {
    alert("Please select a PDF file.");
    return;
  }
  if (file.size > 10 * 1024 * 1024) {
    alert("File is too large. Please upload a PDF under 10 MB.");
    return;
  }
  _selectedFile = file;
  document.getElementById("contract-filename").textContent = file.name;
  document.getElementById("contract-file-chosen").style.display = "flex";
  document.getElementById("contract-drop-zone").style.display = "none";
  document.getElementById("contract-submit-btn").disabled = false;
}

function clearFile() {
  _selectedFile = null;
  document.getElementById("contract-file-chosen").style.display = "none";
  document.getElementById("contract-drop-zone").style.display = "block";
  document.getElementById("contract-submit-btn").disabled = true;
  document.getElementById("contract-file-input").value = "";
}

// ── Submission ────────────────────────────────────────────────────────────────

async function submitContract() {
  if (!_selectedFile) return;

  _showPanel("contracts-loading-panel");
  window.scrollTo({ top: 0, behavior: "smooth" });

  const formData = new FormData();
  formData.append("file", _selectedFile);
  const customerId = sessionStorage.getItem("customerId") || "cus_guest";

  try {
    const res = await fetch(CONTRACT_API, {
      method: "POST",
      headers: { "X-Customer-ID": customerId },
      body: formData,
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `Server error ${res.status}`);
    }

    const analysis = await res.json();
    _renderResults(analysis);
    _showPanel("contracts-results-panel");
  } catch (err) {
    _showPanel("contracts-upload-panel");
    alert(`Analysis failed: ${err.message}`);
  }
}

function resetContract() {
  clearFile();
  _showPanel("contracts-upload-panel");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function _showPanel(id) {
  ["contracts-upload-panel", "contracts-loading-panel", "contracts-results-panel"].forEach((p) => {
    const el = document.getElementById(p);
    if (el) el.style.display = p === id ? "block" : "none";
  });
}

// ── Render results ────────────────────────────────────────────────────────────

function _renderResults(analysis) {
  document.getElementById("page-vendor-type").textContent = analysis.vendor_type || "Contract review";
  document.getElementById("page-vendor-name").textContent = analysis.vendor_name || "Your contract";

  const score = Math.max(0, Math.min(100, analysis.score || 0));
  const circumference = 138.2;
  const arc = document.getElementById("score-arc");
  arc.style.strokeDashoffset = circumference - (score / 100) * circumference;
  arc.className = "score-arc " + (score < 45 ? "danger" : score < 70 ? "caution" : "good");
  document.getElementById("score-num").textContent = score;

  document.getElementById("contract-summary").textContent = analysis.summary || "";

  const order = { high: 0, medium: 1, low: 2 };
  const sorted = [...(analysis.findings || [])].sort(
    (a, b) => (order[a.severity] ?? 3) - (order[b.severity] ?? 3)
  );
  document.getElementById("contract-findings").innerHTML = sorted.map(_findingCard).join("");

  const missing = analysis.missing_protections || [];
  const missingWrap = document.getElementById("contract-missing-wrap");
  missingWrap.style.display = missing.length ? "block" : "none";
  document.getElementById("contract-missing-list").innerHTML =
    missing.map((m) => `<li>${escapeHtml(m)}</li>`).join("");

  const positives = analysis.positives || [];
  const posWrap = document.getElementById("contract-positives-wrap");
  posWrap.style.display = positives.length ? "block" : "none";
  document.getElementById("contract-positives-list").innerHTML =
    positives.map((p) => `<li>${escapeHtml(p)}</li>`).join("");
}

function _findingCard(f) {
  const categoryLabel = (f.category || "").replace(/_/g, " ");
  const quoteHtml = f.quote
    ? `<div class="finding-quote">"${escapeHtml(f.quote)}"</div>`
    : "";
  return `
    <div class="contract-finding severity-${escapeHtml(f.severity)}">
      <span class="finding-badge severity-${escapeHtml(f.severity)}">${escapeHtml(f.severity)}</span>
      <div class="finding-category">${escapeHtml(categoryLabel)}</div>
      ${quoteHtml}
      <div class="finding-explanation">${escapeHtml(f.explanation)}</div>
    </div>
  `;
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.appendChild(document.createTextNode(String(str)));
  return div.innerHTML;
}
