/**
 * outreach.js
 *
 * Handles the "Draft inquiry" modal on the results page.
 * Calls POST /api/outreach/draft with vendor details + planning context,
 * renders the generated subject + body, and provides copy-to-clipboard
 * and mailto: helpers.
 */

// API_BASE is defined in config.js (loaded before this script)
const OUTREACH_API = `${API_BASE}/api/outreach/draft`;

let _currentVendor = null;   // { name, type, address }

// ── Modal open / close ────────────────────────────────────────────────────────

function openDraftModal(vendorData) {
  _currentVendor = typeof vendorData === "string"
    ? JSON.parse(decodeURIComponent(vendorData))
    : vendorData;

  _showDraftView("draft-loading-view");
  document.getElementById("draft-vendor-name-loading").textContent = _currentVendor.name;
  document.getElementById("draft-overlay").classList.add("open");
  document.body.style.overflow = "hidden";

  _fetchDraft();
}

function closeDraftModal(evt) {
  if (evt && evt.target !== document.getElementById("draft-overlay")) return;
  _doCloseDraft();
}

function _doCloseDraft() {
  document.getElementById("draft-overlay").classList.remove("open");
  document.body.style.overflow = "";
}

function regenerateDraft() {
  if (!_currentVendor) return;
  _showDraftView("draft-loading-view");
  _fetchDraft();
}

// ── API call ──────────────────────────────────────────────────────────────────

async function _fetchDraft() {
  const customerId = sessionStorage.getItem("customerId") || "cus_guest";

  // Pull planning context stored by results.js after load
  const intakeSummary = window._intakeSummary || "";

  const payload = {
    vendor_name:    _currentVendor.name,
    vendor_type:    _currentVendor.type,
    vendor_address: _currentVendor.address || "",
    intake_summary: intakeSummary,
  };

  try {
    const res = await fetch(OUTREACH_API, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Customer-ID": customerId,
      },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `Server error ${res.status}`);
    }

    const draft = await res.json();
    _renderDraft(draft);
    _showDraftView("draft-result-view");
  } catch (err) {
    console.error("Draft email failed:", err);
    _showDraftView("draft-error-view");
  }
}

// ── Render ────────────────────────────────────────────────────────────────────

function _renderDraft(draft) {
  document.getElementById("draft-vendor-type-label").textContent =
    (_currentVendor.type || "Vendor") + " inquiry";
  document.getElementById("draft-vendor-name-result").textContent = _currentVendor.name;
  document.getElementById("draft-subject").textContent = draft.subject;
  document.getElementById("draft-body").textContent = draft.body;

  // Build mailto link
  const mailto = `mailto:?subject=${encodeURIComponent(draft.subject)}&body=${encodeURIComponent(draft.body)}`;
  document.getElementById("draft-mailto").href = mailto;
}

function _showDraftView(id) {
  ["draft-loading-view", "draft-result-view", "draft-error-view"].forEach((v) => {
    document.getElementById(v).style.display = v === id ? "block" : "none";
  });
}

// ── Clipboard ─────────────────────────────────────────────────────────────────

async function copyField(elementId, btn) {
  const el = document.getElementById(elementId);
  const text = el.textContent;
  try {
    await navigator.clipboard.writeText(text);
    const original = btn.textContent;
    btn.textContent = "Copied ✓";
    setTimeout(() => { btn.textContent = original; }, 1800);
  } catch {
    // Fallback for non-HTTPS
    const range = document.createRange();
    range.selectNode(el);
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(range);
    document.execCommand("copy");
    window.getSelection().removeAllRanges();
    btn.textContent = "Copied ✓";
    setTimeout(() => { btn.textContent = "Copy"; }, 1800);
  }
}

// Close on Escape
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") _doCloseDraft();
});
