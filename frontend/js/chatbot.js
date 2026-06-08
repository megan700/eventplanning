/**
 * chatbot.js
 *
 * Drives the three-screen UI in index.html:
 *   screen-purchase  → payment / sign-in
 *   screen-chat      → conversational intake via /api/chat/
 *   screen-results   → polls /api/results/{session_id}, then redirects
 *
 * Pinterest integration:
 *   - Widget appears after user first mentions style/vibe
 *   - Calls POST /api/pinterest/analyze to extract style signals via Claude Vision
 *   - Signals are included in the /submit payload to inform vendor ranking
 */

// API_BASE is defined in config.js (loaded before this script)

let customerId   = null;
let chatSessionId = null;
let intakeComplete = false;
let pollInterval   = null;
let styleSignals   = null;   // Set after Pinterest analysis

// Track whether the style topic has come up (to surface the Pinterest widget)
let styleTopicMentioned = false;

// ---------------------------------------------------------------------------
// Screen management
// ---------------------------------------------------------------------------

function showScreen(id) {
  document.querySelectorAll(".screen").forEach((s) => s.classList.remove("active"));
  document.getElementById(id).classList.add("active");
}

// ---------------------------------------------------------------------------
// Purchase screen
// ---------------------------------------------------------------------------

async function purchase() {
  const mockCustomerId = "cus_dev_" + Math.random().toString(36).slice(2, 10);
  sessionStorage.setItem("customerId", mockCustomerId);
  customerId = mockCustomerId;
  showScreen("screen-chat");
  startChat();
}

// ---------------------------------------------------------------------------
// Chat screen
// ---------------------------------------------------------------------------

async function startChat() {
  try {
    const res = await fetch(`${API_BASE}/api/chat/start`, {
      method: "POST",
      headers: { "X-Customer-ID": customerId },
    });
    if (!res.ok) throw new Error(`start failed: ${res.status}`);
    const data = await res.json();
    chatSessionId = data.session_id;
    appendMessage("bot", data.reply);
  } catch (err) {
    appendMessage("bot", `Couldn't connect to the server: ${err.message}. Please refresh and try again.`);
  }
}

function onKey(event) {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    sendMsg();
  }
}

function autoResize(el) {
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 160) + "px";
}

// Style-related keywords — used to surface the Pinterest widget at the right moment
const STYLE_KEYWORDS = [
  "style", "vibe", "aesthetic", "theme", "look", "vision",
  "rustic", "modern", "romantic", "minimalist", "boho", "vintage",
  "garden", "barn", "beach", "elegant", "whimsical", "classic",
  "pinterest", "mood board", "inspiration",
];

function maybeShowPinterestWidget(text) {
  if (styleTopicMentioned) return;
  const lower = text.toLowerCase();
  if (STYLE_KEYWORDS.some((kw) => lower.includes(kw))) {
    styleTopicMentioned = true;
    const widget = document.getElementById("pinterest-widget");
    if (widget) {
      widget.style.display = "block";
      widget.style.animation = "fadeUp 0.3s ease";
    }
  }
}

async function sendMsg() {
  const input = document.getElementById("msg-input");
  const text = input.value.trim();
  if (!text || !chatSessionId) return;

  input.value = "";
  autoResize(input);
  setSendDisabled(true);

  appendMessage("user", text);
  maybeShowPinterestWidget(text);

  try {
    const res = await fetch(`${API_BASE}/api/chat/${chatSessionId}/message`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Customer-ID": customerId,
      },
      body: JSON.stringify({ content: text }),
    });

    if (!res.ok) throw new Error(`message failed: ${res.status}`);
    const data = await res.json();

    appendMessage("bot", data.reply);
    renderIntakePanel(data.intake_state);
    maybeShowPinterestWidget(data.reply);

    if (data.multi_venue_detected) {
      appendMessage("bot", "I noticed you'll need a separate ceremony venue and reception venue — I'll search for both.");
    }

    intakeComplete = data.is_complete;
    document.getElementById("submit-btn").style.display = intakeComplete ? "block" : "none";
  } catch (err) {
    appendMessage("bot", `Error: ${err.message}`);
  } finally {
    setSendDisabled(false);
    document.getElementById("msg-input").focus();
  }
}

async function submitIntake() {
  if (!intakeComplete || !chatSessionId) return;

  document.getElementById("submit-btn").disabled = true;
  document.getElementById("submit-btn").textContent = "Searching…";
  appendMessage("bot", "On it — searching for vendors now. This takes about 30 seconds.");

  try {
    const body = styleSignals ? { style_signals: styleSignals } : {};

    const res = await fetch(`${API_BASE}/api/chat/${chatSessionId}/submit`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Customer-ID": customerId,
      },
      body: JSON.stringify(body),
    });

    if (res.status === 402) {
      const data = await res.json();
      appendMessage("bot", data.detail?.message || "You're out of credits.");
      if (data.detail?.topup_url) {
        appendMessage("bot", `Top up here: ${data.detail.topup_url}`);
      }
      document.getElementById("submit-btn").disabled = false;
      document.getElementById("submit-btn").textContent = "Find my vendors →";
      return;
    }

    if (res.status === 422) {
      const data = await res.json();
      (data.violations || []).forEach(({ message, suggestion }) => {
        appendMessage("bot", message);
        if (suggestion) appendMessage("bot", `Suggestion: ${suggestion}`);
      });
      document.getElementById("submit-btn").disabled = false;
      document.getElementById("submit-btn").textContent = "Find my vendors →";
      return;
    }

    if (!res.ok) throw new Error(`submit failed: ${res.status}`);

    const data = await res.json();
    if (data.warning === "low_credits") {
      document.getElementById("topup-bar").style.display = "flex";
    }

    pollInterval = setInterval(pollResults, 3000);
  } catch (err) {
    appendMessage("bot", `Something went wrong: ${err.message}`);
    document.getElementById("submit-btn").disabled = false;
    document.getElementById("submit-btn").textContent = "Find my vendors →";
  }
}

async function pollResults() {
  if (!chatSessionId) return;

  try {
    const res = await fetch(`${API_BASE}/api/results/${chatSessionId}`, {
      headers: { "X-Customer-ID": customerId },
    });
    if (!res.ok) throw new Error(`poll failed: ${res.status}`);

    const data = await res.json();
    if (data.status === "ready") {
      clearInterval(pollInterval);
      appendMessage("bot", "Your vendor shortlist is ready!");
      sessionStorage.setItem("planningResults", JSON.stringify(data.result));
      window.location.href = "results.html";
    }
  } catch (err) {
    clearInterval(pollInterval);
    appendMessage("bot", `Error fetching results: ${err.message}`);
  }
}

function topup() {
  const url = sessionStorage.getItem("topupUrl") || "/topup";
  window.open(url, "_blank");
}

// ---------------------------------------------------------------------------
// Pinterest analysis
// ---------------------------------------------------------------------------

async function analyzePinterest() {
  const input = document.getElementById("pinterest-input");
  const btn   = document.getElementById("pinterest-btn");
  const url   = input.value.trim();

  if (!url) {
    input.focus();
    return;
  }

  btn.disabled = true;
  btn.textContent = "Analyzing…";

  try {
    const res = await fetch(`${API_BASE}/api/pinterest/analyze`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Customer-ID": customerId,
      },
      body: JSON.stringify({ url }),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      const msg = err.detail || "Could not analyze that board. Make sure it's public.";
      appendMessage("bot", `Pinterest: ${msg}`);
      return;
    }

    const signals = await res.json();
    styleSignals = signals;
    renderMoodBoard(signals);

    appendMessage(
      "bot",
      `I analyzed your Pinterest board — ${signals.mood ? `it reads as "${signals.mood}"` : "beautiful taste!"}. ` +
      `I'll use this to find vendors that match your aesthetic.`
    );
  } catch (err) {
    appendMessage("bot", `Couldn't analyze the board: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "Analyze →";
  }
}

function renderMoodBoard(signals) {
  const board    = document.getElementById("mood-board");
  const palette  = document.getElementById("mood-palette");
  const label    = document.getElementById("mood-label");
  const summary  = document.getElementById("mood-summary");
  const keywords = document.getElementById("mood-keywords");

  palette.innerHTML = (signals.palette || [])
    .map((hex) => `<div class="palette-swatch" style="background:${escapeHtml(hex)}" title="${escapeHtml(hex)}"></div>`)
    .join("");

  label.textContent   = signals.mood || "";
  summary.textContent = signals.aesthetic_summary || "";

  keywords.innerHTML = (signals.keywords || [])
    .map((kw) => `<span class="mood-keyword">${escapeHtml(kw)}</span>`)
    .join("");

  board.classList.add("visible");
}

// ---------------------------------------------------------------------------
// Intake panel (live field preview)
// ---------------------------------------------------------------------------

const FIELD_LABELS = {
  location:             "Location",
  guest_count:          "Guests",
  budget_usd:           "Budget",
  style:                "Style",
  date_preference:      "Date",
  catering_preference:  "Catering",
  religious_background: "Religion",
  dietary_restrictions: "Dietary",
  indoor_outdoor:       "Setting",
  extra_notes:          "Notes",
};

function renderIntakePanel(state) {
  const panel = document.getElementById("intake-panel");
  if (!state || Object.keys(state).length === 0) return;

  const rows = Object.entries(FIELD_LABELS)
    .filter(([key]) => state[key] != null && state[key] !== "" && state[key] !== false)
    .map(([key, label]) => {
      let val = state[key];
      if (Array.isArray(val)) val = val.join(", ");
      if (typeof val === "object" && val !== null) val = val.human_readable || JSON.stringify(val);
      if (key === "budget_usd") val = "$" + Number(val).toLocaleString();
      return `<div class="intake-row"><span class="intake-label">${label}</span><span class="intake-val">${escapeHtml(String(val))}</span></div>`;
    });

  panel.innerHTML = rows.length
    ? `<div class="intake-title">What I know so far</div>${rows.join("")}`
    : "";
}

// ---------------------------------------------------------------------------
// UI helpers
// ---------------------------------------------------------------------------

function appendMessage(role, text) {
  const log = document.getElementById("chat-log");

  // Fade out the welcome banner on first real message
  const banner = document.getElementById("chat-welcome-banner");
  if (banner) {
    banner.style.transition = "opacity 0.4s ease";
    banner.style.opacity = "0";
    setTimeout(() => banner.remove(), 400);
  }

  const wrapper = document.createElement("div");
  wrapper.className = `message ${role}`;
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = text;
  wrapper.appendChild(bubble);
  log.appendChild(wrapper);
  log.scrollTop = log.scrollHeight;
}

function setSendDisabled(disabled) {
  document.getElementById("send-btn").disabled = disabled;
  document.getElementById("msg-input").disabled = disabled;
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.appendChild(document.createTextNode(str));
  return div.innerHTML;
}

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------

function unlockResultsNav() {
  const link = document.getElementById("nav-results-link");
  if (link && sessionStorage.getItem("planningResults")) {
    link.classList.remove("disabled");
  }
}

document.addEventListener("DOMContentLoaded", () => {
  unlockResultsNav();
  const submitBtn = document.getElementById("submit-btn");
  if (submitBtn) submitBtn.style.display = "none";

  // Support both query param (?plan=1) and sessionStorage flag (set by nav links)
  const params = new URLSearchParams(window.location.search);
  const wantsChat = params.get("plan") === "1" || sessionStorage.getItem("openChat") === "1";
  sessionStorage.removeItem("openChat");

  if (wantsChat) {
    const stored = sessionStorage.getItem("customerId");
    if (stored) {
      customerId = stored;
      showScreen("screen-chat");
      startChat();
    } else {
      // No session yet — show purchase screen with context
      showScreen("screen-purchase");
      const sub = document.querySelector("#screen-purchase .sub");
      if (sub) {
        sub.textContent = "Purchase a planning session to get started — then our AI planner will walk you through the rest.";
      }
    }
  }
});
