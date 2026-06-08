/**
 * contracts.js
 *
 * Contract analyzer modal: drag-and-drop PDF upload, multipart POST to
 * /api/contracts/analyze, structured findings display with severity badges
 * and a circular score ring.
 */

// API_BASE is defined in config.js (loaded before this script)
const CONTRACT_API = `${API_BASE}/api/contracts/analyze`;

let _selectedFile = null;

// ── Modal open / close ────────────────────────────────────────────────────────

function openContractModal() {
  document.getElementById("contract-overlay").classList.add("open");
  document.body.style.overflow = "hidden";
}

function closeContractModal(evt) {
  if (evt && evt.target !== document.getElementById("contract-overlay")) return;
  _doCloseModal();
}

function _doCloseModal() {
  document.getElementById("contract-overlay").classList.remove("open");
  document.body.style.overflow = "";
}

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

  _showView("contract-loading-view");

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
    _showView("contract-results-view");
  } catch (err) {
    _showView("contract-upload-view");
    alert(`Analysis failed: ${err.message}`);
  }
}

function resetContract() {
  clearFile();
  _showView("contract-upload-view");
}

function _showView(id) {
  ["contract-upload-view", "contract-loading-view", "contract-results-view"].forEach((v) => {
    document.getElementById(v).style.display = v === id ? "block" : "none";
  });
}

// ── Render results ────────────────────────────────────────────────────────────

function _renderResults(analysis) {
  // Header
  document.getElementById("results-vendor-type").textContent =
    analysis.vendor_type || "Contract review";
  document.getElementById("results-vendor-name").textContent =
    analysis.vendor_name || "Your contract";

  // Score ring
  const score = Math.max(0, Math.min(100, analysis.score || 0));
  const circumference = 138.2;
  const offset = circumference - (score / 100) * circumference;
  const arc = document.getElementById("score-arc");
  arc.style.strokeDashoffset = offset;
  arc.className = "score-arc " + (score < 45 ? "danger" : score < 70 ? "caution" : "good");
  document.getElementById("score-num").textContent = score;

  // Summary
  document.getElementById("contract-summary").textContent = analysis.summary || "";

  // Findings — sort high → medium → low
  const order = { high: 0, medium: 1, low: 2 };
  const sorted = [...(analysis.findings || [])].sort(
    (a, b) => (order[a.severity] ?? 3) - (order[b.severity] ?? 3)
  );

  const findingsEl = document.getElementById("contract-findings");
  findingsEl.innerHTML = sorted.map(_findingCard).join("");

  // Missing protections
  const missing = analysis.missing_protections || [];
  const missingWrap = document.getElementById("contract-missing-wrap");
  if (missing.length) {
    missingWrap.style.display = "block";
    document.getElementById("contract-missing-list").innerHTML =
      missing.map((m) => `<li>${escapeHtml(m)}</li>`).join("");
  } else {
    missingWrap.style.display = "none";
  }

  // Positives
  const positives = analysis.positives || [];
  const posWrap = document.getElementById("contract-positives-wrap");
  if (positives.length) {
    posWrap.style.display = "block";
    document.getElementById("contract-positives-list").innerHTML =
      positives.map((p) => `<li>${escapeHtml(p)}</li>`).join("");
  } else {
    posWrap.style.display = "none";
  }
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

// Close on Escape
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") _doCloseModal();
});
