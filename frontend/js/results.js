/**
 * results.js
 *
 * Reads PlanningResults from sessionStorage and renders the vendor shortlist.
 * No API calls are made here — data was written to sessionStorage by chatbot.js
 * after polling completed.
 *
 * Demo mode: add ?demo=1 to the URL to load a rich set of sample results.
 */

// ── Demo data ─────────────────────────────────────────────────────────────────
const DEMO_RESULTS = {
  intake_summary: "A romantic autumn wedding for 120 guests in San Francisco, CA. Saturday, October 18, 2025. Total budget $85,000. Elegant garden-party style with hints of Italian villa — warm candlelight, lush florals, and a seated dinner under the stars.",
  estimated_budget_breakdown: {
    venue: 18000,
    catering: 22000,
    photography: 7500,
    florals: 9000,
    music: 4500,
    other: 24000,
  },
  venues: [
    { rank: 1, name: "Filoli Historic House & Garden", address: "86 Canada Rd, Woodside, CA 94062", rating: 4.9, review_count: 312, price_level: "$$$", reason: "Stunning Italian-inspired gardens with indoor/outdoor ceremony space for up to 200 guests. Autumn foliage creates a natural backdrop that matches your vision perfectly.", google_maps_url: "https://maps.google.com/?q=Filoli+Historic+House+Garden" },
    { rank: 2, name: "The Bently Reserve", address: "301 Battery St, San Francisco, CA 94111", rating: 4.8, review_count: 187, price_level: "$$$", reason: "Grand Beaux-Arts banking hall in downtown SF. Soaring 40-foot ceilings, marble columns, and warm candlelight create exactly the romantic elegance you described.", google_maps_url: "https://maps.google.com/?q=The+Bently+Reserve+San+Francisco" },
    { rank: 3, name: "Cavallo Point Lodge", address: "601 Murray Circle, Sausalito, CA 94965", rating: 4.7, review_count: 229, price_level: "$$$", reason: "A national landmark overlooking the Golden Gate. Historic and contemporary buildings blend seamlessly, with sweeping bay views ideal for an autumn evening reception.", google_maps_url: "https://maps.google.com/?q=Cavallo+Point+Lodge+Sausalito" },
  ],
  caterers: [
    { rank: 1, name: "Paula LeDuc Fine Catering", address: "356 24th St, Oakland, CA 94612", rating: 4.9, review_count: 143, price_level: "$$$", reason: "The Bay Area's most acclaimed luxury caterer. Farm-to-table menus built around Northern California's seasonal harvest — autumn tasting menus are their strongest season.", google_maps_url: "https://maps.google.com/?q=Paula+LeDuc+Fine+Catering" },
    { rank: 2, name: "McCall's Catering & Events", address: "1630 Rollins Rd, Burlingame, CA 94010", rating: 4.8, review_count: 98, price_level: "$$$", reason: "Specializes in plated dinners for 80–200 guests. Their Italian-influenced menu aligns perfectly with the villa aesthetic, and they're experienced with al-fresco evening receptions.", google_maps_url: "https://maps.google.com/?q=McCall+Catering+Burlingame" },
    { rank: 3, name: "Taste Catering & Event Planning", address: "1 South Park, San Francisco, CA 94107", rating: 4.7, review_count: 211, price_level: "$$", reason: "Excellent value without compromising quality. Strong track record with garden weddings at your guest count and budget. Flexible on menu customization.", google_maps_url: "https://maps.google.com/?q=Taste+Catering+San+Francisco" },
  ],
  florists: [
    { rank: 1, name: "Gorgeous & Green", address: "415 Brannan St, San Francisco, CA 94107", rating: 4.9, review_count: 267, price_level: "$$$", reason: "Renowned for lush, garden-gathered arrangements using dahlias, garden roses, and seasonal foliage. Their autumn palette — burnt amber, burgundy, ivory — is exactly your vision.", google_maps_url: "https://maps.google.com/?q=Gorgeous+Green+San+Francisco" },
    { rank: 2, name: "Honey & Poppies", address: "2198 Market St, San Francisco, CA 94114", rating: 4.8, review_count: 189, price_level: "$$", reason: "Boutique studio known for romantic, overgrown Italian garden arrangements. Specializes in candlelight-friendly low centerpieces perfect for seated dinners.", google_maps_url: "https://maps.google.com/?q=Honey+Poppies+San+Francisco" },
    { rank: 3, name: "Krista Jon", address: "Marin County, CA", rating: 4.9, review_count: 134, price_level: "$$$", reason: "Top-rated Marin florist with a signature editorial style — sculptural, wild, and deeply romantic. Frequently featured in Vogue Weddings and Martha Stewart Weddings.", google_maps_url: "https://maps.google.com/?q=Krista+Jon+Floral+Marin" },
  ],
  photographers: [
    { rank: 1, name: "Erica Serena Studios", address: "San Francisco Bay Area, CA", rating: 5.0, review_count: 312, price_level: "$$$", reason: "Editorial fine-art photographer with a deep portfolio of outdoor golden-hour and candlelit receptions. Booked 12–18 months in advance — your October date has a window.", google_maps_url: "https://maps.google.com/?q=Erica+Serena+Studios+San+Francisco" },
    { rank: 2, name: "Elisabeth Carol Photography", address: "San Francisco, CA 94110", rating: 4.9, review_count: 201, price_level: "$$", reason: "Soft, film-inspired photography style that captures intimate moments beautifully. Specializes in garden and estate weddings in exactly your size range.", google_maps_url: "https://maps.google.com/?q=Elisabeth+Carol+Photography" },
    { rank: 3, name: "Bowerbird Photography", address: "Oakland, CA 94601", rating: 4.8, review_count: 178, price_level: "$$", reason: "Documentary-leaning style that lets the emotion lead. Strong low-light performance — ideal for your candlelit evening reception.", google_maps_url: "https://maps.google.com/?q=Bowerbird+Photography+Oakland" },
  ],
  cross_sell_suggestions: [
    {
      category: "videographer",
      hook: "87% of couples say a wedding film is the gift they return to most.",
      vendors: [
        { rank: 1, name: "Two Birds Films", address: "San Francisco, CA", rating: 4.9, review_count: 156, price_level: "$$", reason: "Cinematic storytelling style with a light, editorial aesthetic. Their autumn films are exceptional — warm tones and natural light are their signature.", google_maps_url: "https://maps.google.com/?q=Two+Birds+Films+San+Francisco" },
        { rank: 2, name: "Aperture Wedding Films", address: "Oakland, CA", rating: 4.8, review_count: 89, price_level: "$$$", reason: "Feature-film production quality. Shoots on cinema-grade lenses with natural light only.", google_maps_url: "https://maps.google.com/?q=Aperture+Wedding+Films" },
      ],
    },
    {
      category: "baker",
      hook: "A cake that photographs as beautifully as it tastes — these bakers nail both.",
      vendors: [
        { rank: 1, name: "Tartine Manufactory", address: "595 Alabama St, San Francisco, CA 94110", rating: 4.9, review_count: 1842, price_level: "$$", reason: "San Francisco institution. Their seasonal cakes — fig, olive oil, autumn spice — are extraordinary. Stunning simple designs that photograph beautifully.", google_maps_url: "https://maps.google.com/?q=Tartine+Manufactory+San+Francisco" },
        { rank: 2, name: "Nadia & Co. Cake Studio", address: "Noe Valley, San Francisco, CA", rating: 4.8, review_count: 203, price_level: "$$$", reason: "Custom wedding cakes with an editorial aesthetic — hand-painted florals, textured fondant, and architectural tiers that become a centerpiece of the room.", google_maps_url: "https://maps.google.com/?q=Nadia+Co+Cake+Studio+San+Francisco" },
      ],
    },
  ],
};

// ── Init ──────────────────────────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
  // ?demo=1 — load sample data without a backend session
  const params = new URLSearchParams(window.location.search);
  if (params.get("demo") === "1" && !sessionStorage.getItem("planningResults")) {
    sessionStorage.setItem("planningResults", JSON.stringify(DEMO_RESULTS));
    sessionStorage.setItem("customerId", "cus_demo");
    // Also unlock results nav
    const link = document.getElementById("nav-results-link");
    if (link) link.classList.remove("disabled");
  }

  const raw = sessionStorage.getItem("planningResults");

  if (!raw) {
    const hasSession = !!sessionStorage.getItem("customerId");
    const ctaHref   = "index.html";
    const ctaLabel  = hasSession ? "Continue planning →" : "Start planning →";
    if (hasSession) sessionStorage.setItem("openChat", "1");

    document.getElementById("results-container").innerHTML = `
      <div class="results-empty">
        <p class="results-empty-eyebrow">Nothing here yet</p>
        <div class="results-empty-title">Your shortlist is waiting</div>
        <div class="red-rule" style="margin: 14px auto 20px;"></div>
        <p class="results-empty-sub">Tell us about your wedding — date, location, budget, and style — and we'll find your perfect venues, caterers, photographers, and florists.</p>
        <a class="results-empty-btn" href="${ctaHref}">${ctaLabel}</a>
      </div>
    `;
    return;
  }

  const results = JSON.parse(raw);

  // Store intake context for email drafting
  window._intakeSummary = results.intake_summary || "";

  document.getElementById("summary-text").textContent = results.intake_summary;

  renderBudget(results.estimated_budget_breakdown);
  renderCategory("venues-list", results.venues, "Venue");
  renderCategory("caterers-list", results.caterers, "Caterer");
  renderCategory("florists-list", results.florists, "Florist");
  renderCategory("photographers-list", results.photographers, "Photographer");
  renderCrossSell(results.cross_sell_suggestions);
});

/** Render a single vendor category as a list of cards */
function renderCategory(containerId, vendors, vendorType) {
  const container = document.getElementById(containerId);
  if (!vendors || vendors.length === 0) {
    container.innerHTML = "<p class='empty'>No vendors found for this category.</p>";
    return;
  }

  container.innerHTML = vendors
    .sort((a, b) => a.rank - b.rank)
    .map((v) => vendorCard(v, vendorType))
    .join("");
}

function vendorCard(vendor, vendorType) {
  const stars = vendor.rating ? `★ ${vendor.rating.toFixed(1)}` : "No rating";
  const reviews = vendor.review_count ? `(${vendor.review_count.toLocaleString()} reviews)` : "";
  const price = vendor.price_level ? `<span class="price-level">${vendor.price_level}</span>` : "";
  const mapsLink = vendor.google_maps_url
    ? `<a href="${vendor.google_maps_url}" target="_blank" rel="noopener">View on Google Maps →</a>`
    : "";

  // Encode vendor data for the draft button
  const vendorData = encodeURIComponent(JSON.stringify({
    name: vendor.name,
    type: vendorType || "",
    address: vendor.address || "",
  }));

  return `
    <div class="vendor-card">
      <div class="vendor-header">
        <span class="vendor-rank">#${vendor.rank}</span>
        <h3 class="vendor-name">${escapeHtml(vendor.name)}</h3>
        ${price}
      </div>
      <p class="vendor-address">${escapeHtml(vendor.address)}</p>
      <p class="vendor-rating">${stars} ${reviews}</p>
      <p class="vendor-reason">${escapeHtml(vendor.reason)}</p>
      <div class="vendor-links">
        ${mapsLink}
        <button class="draft-email-btn" onclick="openDraftModal(${vendorData})">
          Draft inquiry →
        </button>
      </div>
    </div>
  `;
}

function renderBudget(breakdown) {
  const container = document.getElementById("budget-breakdown");
  if (!breakdown) return;

  const total = Object.values(breakdown).reduce((sum, v) => sum + v, 0);

  container.innerHTML = Object.entries(breakdown)
    .map(([category, amount]) => {
      const pct = total > 0 ? Math.round((amount / total) * 100) : 0;
      return `
        <div class="budget-row">
          <span class="budget-label">${capitalize(category)}</span>
          <div class="budget-bar-wrap">
            <div class="budget-bar" style="width: ${pct}%"></div>
          </div>
          <span class="budget-amount">$${amount.toLocaleString()}</span>
        </div>
      `;
    })
    .join("");
}

const CATEGORY_LABELS = {
  dj:             "DJ / Band",
  videographer:   "Videographer",
  baker:          "Wedding Cake",
  hair_makeup:    "Hair & Makeup",
  transportation: "Transportation",
};

function renderCrossSell(suggestions) {
  if (!suggestions || suggestions.length === 0) return;

  document.getElementById("cross-sell-section").style.display = "block";
  const container = document.getElementById("cross-sell-list");

  container.innerHTML = suggestions.map((s) => {
    const label = CATEGORY_LABELS[s.category] || capitalize(s.category.replace("_", " "));
    const vendorCards = (s.vendors || [])
      .sort((a, b) => a.rank - b.rank)
      .map((v) => vendorCard(v, label))
      .join("");

    return `
      <div class="cross-sell-card">
        <div class="cross-sell-category-header">
          <h3 class="cross-sell-category">${escapeHtml(label)}</h3>
          <p class="cross-sell-hook">${escapeHtml(s.hook)}</p>
        </div>
        <div class="cross-sell-vendors">${vendorCards || "<p class='empty'>No vendors found.</p>"}</div>
      </div>
    `;
  }).join("");
}

function capitalize(str) {
  return str.charAt(0).toUpperCase() + str.slice(1);
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.appendChild(document.createTextNode(str));
  return div.innerHTML;
}
