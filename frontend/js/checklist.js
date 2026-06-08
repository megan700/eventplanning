/**
 * checklist.js — Vow & Venue wedding checklist
 *
 * Features:
 *   - Phase-gated timeline (12+ months → final week)
 *   - Gender-neutral language configurable at setup
 *   - Style-aware invite tasks (traditional/mixed/digital)
 *   - Collaborator roles (can edit / view only)
 *   - Per-task guidance with tips, price ranges, and action prompts
 *   - Context-triggered cross-sells (one per task, dismiss-able)
 *   - OCR/address import widget for save-the-dates
 */

'use strict';

// ── Global state ──────────────────────────────────────────────────────────────
const state = {
  coupleLabel:   'bride & groom',
  inviteStyle:   'traditional',   // 'traditional' | 'mixed' | 'digital'
  collaborators: [],              // [{ name, role, initials }]
  done:          {},              // taskId → { by: string }
  dismissed:     new Set(),       // dismissed xsell IDs
  expanded:      new Set(),       // expanded task IDs
  activePhase:   'p1',
};

// ── Setup interactions ────────────────────────────────────────────────────────
const setupSelections = { couple: 'bride & groom', invite: 'traditional' };

// Curated avatar color palette — each new collaborator gets the next color
const COLLAB_COLORS = [
  '#98c1d9', // steel blue (brand)
  '#c9b99a', // warm sand
  '#a8c5a0', // sage green
  '#d4a5a5', // blush rose
  '#b5c4d0', // slate
  '#c8b5d4', // lavender
  '#d4c4a0', // champagne
  '#a5b5c8', // periwinkle
];

// Meaningful role options with display labels
const ROLES = [
  { value: 'moh',         label: 'Maid of Honor'   },
  { value: 'bestman',     label: 'Best Man'         },
  { value: 'parent',      label: 'Parent'           },
  { value: 'planner',     label: 'Wedding Planner'  },
  { value: 'bridesmaid',  label: 'Bridesmaid'       },
  { value: 'groomsman',   label: 'Groomsman'        },
  { value: 'collaborator',label: 'Helper'           },
  { value: 'viewer',      label: 'View only'        },
];

function _makeCollab(name, index) {
  const trimmed = name.trim();
  if (!trimmed) return null;
  return {
    name:     trimmed,
    role:     'collaborator',
    initials: trimmed.slice(0, 2).toUpperCase(),
    color:    COLLAB_COLORS[index % COLLAB_COLORS.length],
    id:       Math.random().toString(36).slice(2, 9),
  };
}

function selectOpt(el, group, value) {
  el.closest('.style-options').querySelectorAll('.style-opt')
    .forEach(o => o.classList.remove('selected'));
  el.classList.add('selected');
  setupSelections[group] = value;
}

function addCollab(fromPanel) {
  const inputId = fromPanel ? 'panel-collab-input' : 'collab-input';
  const inp = document.getElementById(inputId);
  const raw = inp.value.trim();
  if (!raw) return;

  // Split on commas — each name becomes a distinct person
  const names = raw.split(',').filter(n => n.trim());
  const startIndex = state.collaborators.length;
  names.forEach((name, i) => {
    const c = _makeCollab(name, startIndex + i);
    if (c) state.collaborators.push(c);
  });

  inp.value = '';
  renderCollabList();
  renderNavAvatars();
  if (fromPanel) renderPanelCollabs();
}

function addCollabFromPanel() { addCollab(true); }

function removeCollab(id) {
  state.collaborators = state.collaborators.filter(c => c.id !== id);
  renderCollabList();
  renderNavAvatars();
}

function _roleOptions(current) {
  return ROLES.map(r =>
    `<option value="${r.value}" ${r.value === current ? 'selected' : ''}>${r.label}</option>`
  ).join('');
}

function _shareLink(collab) {
  const base = window.location.origin + window.location.pathname;
  return `${base}?collab=${collab.id}&role=${collab.role}`;
}

function renderCollabList() {
  const list = document.getElementById('collabs-list');
  list.innerHTML = state.collaborators.map(c => `
    <div class="collab-card">
      <div class="collab-card-left">
        <div class="collab-avatar-lg" style="background:${c.color}">${c.initials}</div>
        <div class="collab-card-info">
          <div class="collab-card-name">${c.name}</div>
          <select class="collab-role-sel" onchange="updateCollabRole('${c.id}',this.value)">
            ${_roleOptions(c.role)}
          </select>
        </div>
      </div>
      <div class="collab-card-actions">
        <button class="collab-share-btn" onclick="copyShareLink('${c.id}')" title="Copy invite link">
          Share ↗
        </button>
        <button class="collab-remove" onclick="removeCollab('${c.id}')">×</button>
      </div>
    </div>`).join('');
}

function updateCollabRole(id, role) {
  const c = state.collaborators.find(c => c.id === id);
  if (c) c.role = role;
}

function copyShareLink(id) {
  const c = state.collaborators.find(c => c.id === id);
  if (!c) return;
  const link = _shareLink(c);
  navigator.clipboard.writeText(link).then(() => {
    // Brief visual confirmation
    const btn = document.querySelector(`[onclick="copyShareLink('${id}')"]`);
    if (btn) { btn.textContent = 'Copied!'; setTimeout(() => { btn.textContent = 'Share ↗'; }, 1800); }
  }).catch(() => window.prompt('Copy this link:', link));
}

function renderNavAvatars() {
  document.getElementById('nav-avatars').innerHTML =
    state.collaborators.slice(0, 3)
      .map(c => `<div class="avatar" style="background:${c.color}">${c.initials}</div>`)
      .join('');
}

function renderPanelCollabs() {
  document.getElementById('panel-collab-list').innerHTML =
    state.collaborators.map(c => `
      <div class="collab-card">
        <div class="collab-card-left">
          <div class="collab-avatar-lg" style="background:${c.color}">${c.initials}</div>
          <div class="collab-card-info">
            <div class="collab-card-name">${c.name}</div>
            <select class="collab-role-sel" onchange="updateCollabRole('${c.id}',this.value)">
              ${_roleOptions(c.role)}
            </select>
          </div>
        </div>
        <div class="collab-card-actions">
          <button class="collab-share-btn" onclick="copyShareLink('${c.id}')">Share ↗</button>
          <button class="collab-remove" onclick="removeCollab('${c.id}');renderPanelCollabs()">×</button>
        </div>
      </div>`).join('');
}

function openCollabPanel() {
  renderPanelCollabs();
  document.getElementById('collab-overlay').classList.add('open');
}

function closeCollabPanel(e) {
  if (!e || e.target === document.getElementById('collab-overlay')) {
    document.getElementById('collab-overlay').classList.remove('open');
  }
}

function beginChecklist() {
  state.coupleLabel = setupSelections.couple;
  state.inviteStyle = setupSelections.invite;

  document.getElementById('setup-screen').classList.remove('active');
  document.getElementById('checklist-screen').classList.add('active');

  if (state.collaborators.length) {
    document.getElementById('collab-nav-btn').style.display = 'flex';
    renderNavAvatars();
  }

  const collabNote = state.collaborators.length
    ? ` · ${state.collaborators.map(c => c.name).join(', ')} can see this too`
    : '';
  document.getElementById('hero-sub').textContent =
    `Checklist for ${state.coupleLabel}${collabNote}`;

  render();
}

// ── Cross-sell definitions ────────────────────────────────────────────────────
const XSELLS = {
  'ring-insured': {
    partner: 'Jewelers Mutual', cta: 'Get a free quote →',
    headline: 'Protect the ring before it leaves the house',
    why: 'Most homeowner policies cap jewelry at $1,500 and exclude mysterious disappearance. A standalone rider costs ~$1–2 per $100 of value.',
    icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M12 22c5.523 0 10-4.477 10-10S17.523 2 12 2 2 6.477 2 12s4.477 10 10 10z"/><path d="M8 12l2.5 2.5L16 9"/></svg>`,
  },
  'budget-set': {
    partner: 'Zola Budget', cta: 'Open budget tracker →',
    headline: 'Track every dollar in one place',
    why: 'Couples who track spending save 23% on average. Zola\'s free tool syncs vendor payments and alerts you when approaching a category limit.',
    icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/></svg>`,
  },
  'venue-booked': {
    partner: 'WedSafe', cta: 'See coverage options →',
    headline: 'What if the venue has to cancel?',
    why: 'Wedding cancellation insurance covers deposits and non-recoverable costs. Average policy: $185.',
    icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>`,
  },
  'save-date-traditional': {
    partner: 'Artifact Uprising', cta: 'Browse stationery →',
    headline: 'Paper save-the-dates your guests will keep',
    why: 'Letterpress and foil-stamped cards start at $2.50 each. Order samples before committing.',
    icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>`,
  },
  'save-date-digital': {
    partner: 'Paperless Post', cta: 'Browse designs →',
    headline: 'Digital save-the-dates with real-time RSVP tracking',
    why: 'Beautiful animated designs, instant delivery, and you see exactly who opened it. Free tier covers most weddings.',
    icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"/></svg>`,
  },
  'invitations-ordered': {
    partner: 'Minted', cta: 'See wedding stationery →',
    headline: 'Invitation suites from independent artists',
    why: 'Every style from minimal to ornate. Order a $5 sample pack (credited toward purchase) before placing a full order.',
    icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>`,
  },
  'registry-created': {
    partner: 'Zola Registry', cta: 'Start your registry →',
    headline: 'One link for every gift, including cash funds',
    why: 'Guests overwhelmingly prefer a single registry link. Zola lets you pull from any store and set up a honeymoon fund.',
    icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M20.84 4.61a5.5 5.5 0 00-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 00-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 000-7.78z"/></svg>`,
  },
  'honeymoon-booked': {
    partner: 'Faye Travel Insurance', cta: 'Get covered →',
    headline: 'Travel insurance built for honeymoons',
    why: 'Trip cancellation, medical coverage abroad, and 24/7 concierge in one app. Average honeymoon policy: $120 for two.',
    icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M3 17l4-8 4 4 4-6 4 10"/></svg>`,
  },
};

// ── Checklist data ────────────────────────────────────────────────────────────
function buildPhases() {
  const il = state.inviteStyle;
  const showTrad = il === 'traditional' || il === 'mixed';
  const showDig  = il === 'digital'     || il === 'mixed';

  return [
    // ── 12+ months ────────────────────────────────────────────────────────────
    {
      id: 'p1', label: '12+ months', title: 'Getting started', sub: '12 or more months before',
      sections: [
        { label: 'First decisions', tasks: [
          { id: 'celebrated',   text: 'Celebrate your engagement',
            note: 'Take a breath — this is the beginning.' },
          { id: 'budget-set',   text: 'Set your overall wedding budget', xsell: 'budget-set',
            guidance: 'Decide on a total number before speaking to any vendor.',
            tips: ['Average US wedding: $30,000. Median: $20,000.', 'Rough split: 35% venue, 35% catering, 12% photography, 10% florals, 8% other.', 'Build in a 10% buffer for surprises.'],
            price: 'Variable', actions: [{ label: 'Build a budget →', prompt: 'Help me build a wedding budget from scratch' }] },
          { id: 'guest-list',   text: 'Draft your initial guest list',
            note: 'This number drives venue capacity, catering, and budget.',
            guidance: 'Start with a dream list, then cut to fit budget and venue.',
            tips: ['Each guest costs $150–$300 on average across all spend.', 'Cutting 20 guests typically saves $3,000–$6,000.', 'Get both families\' lists early — they always grow.'],
            price: 'Free', actions: [{ label: 'Help me cut the list →', prompt: 'Help me think through trimming our wedding guest list diplomatically' }] },
          { id: 'date-range',   text: 'Identify your preferred dates and season',
            guidance: 'Lock a rough window before booking anything.',
            tips: ['Saturday evenings are most expensive. Friday and Sunday save 15–30%.', 'Peak season (May–October) books fastest — venues fill 12–14 months out.'],
            price: 'Free' },
          { id: 'style-vision', text: 'Define your overall style and vibe',
            note: 'Mood boards or a few keywords. Get aligned before vendors ask.' },
        ]},
        { label: 'Protection', tasks: [
          { id: 'ring-insured', text: 'Insure the engagement ring', xsell: 'ring-insured',
            guidance: 'Don\'t wait until after the honeymoon. Add it to your policy before wearing it out.',
            tips: ['Get an independent appraisal — the receipt isn\'t always accepted.', 'Scheduled personal property riders cover loss, theft, and mysterious disappearance.', 'Annual cost: ~$1–2 per $100 of appraised value.'],
            price: '$60–$200/year' },
        ]},
      ],
    },

    // ── 11 months ─────────────────────────────────────────────────────────────
    {
      id: 'p2', label: '11 months out', title: 'Venue & attire', sub: 'About 11 months before the wedding',
      sections: [
        { label: 'Venue', tasks: [
          { id: 'venues-toured', text: 'Tour at least 3 venues',
            guidance: 'First tour is about feel. Second is about questions. Third is about comparison.',
            tips: ['Ask what\'s included: tables, chairs, linens, AV, parking.', 'Confirm exclusive use or who else might be on-site that day.', 'Popular venues book 12–18 months out — start immediately.'],
            price: '$3,000–$15,000 typical', actions: [{ label: 'Search venues →', prompt: 'Find wedding venues near me' }] },
          { id: 'venue-booked', text: 'Book your venue and pay the deposit', xsell: 'venue-booked',
            guidance: 'Everything else in your planning timeline flows from this locked date.',
            tips: ['Read cancellation and rescheduling terms carefully before signing.', 'Confirm catering policy — exclusive caterer vs. bring your own.'],
            price: 'Deposit typically 25–50%' },
        ]},
        { label: 'Attire', tasks: [
          { id: 'dress-ordered', text: 'Order your wedding attire',
            guidance: 'Most bridal gowns take 5–6 months to produce, plus 2–3 months for alterations. Ordering now gives you comfortable breathing room.',
            tips: ['Order one size up — alterations take in, they can\'t always let out.', 'Budget for alterations separately: $200–$800.', 'Designer gowns can take 8–10 months to produce — ask your boutique immediately.', 'Bring shoes with the correct heel height to your first fitting.'],
            price: '$1,500–$6,000 average' },
          { id: 'party-attire', text: 'Decide on wedding party attire and share details',
            guidance: 'The earlier people know, the more time they have to budget and order.',
            tips: ['Mixing complementary shades of one color is more forgiving than exact matching.', 'Confirm who pays for what before asking anyone to buy anything.', 'Out-of-town attendants may need to order online — check sizing and return policies.'],
            price: '$150–$400 per person' },
        ]},
      ],
    },

    // ── 10 months ─────────────────────────────────────────────────────────────
    {
      id: 'p3', label: '10 months out', title: 'Photography & officiant', sub: 'About 10 months before the wedding',
      sections: [
        { label: 'Core vendors', tasks: [
          { id: 'photographer', text: 'Book your photographer',
            guidance: 'Top photographers fill their calendar 12–18 months out. This is your most time-sensitive booking after the venue.',
            tips: ['Review full galleries from 2–3 complete weddings, not just highlight reels.', 'Clarify: who owns the images, how many edited files are delivered, and the timeline.', 'Second shooter is often worth the extra cost for large weddings.'],
            price: '$2,500–$8,000', actions: [{ label: 'Search photographers →', prompt: 'Find wedding photographers near me' }] },
          { id: 'officiant', text: 'Hire your officiant',
            guidance: 'For religious ceremonies, confirm the house of worship\'s requirements and any pre-marital counseling requirements.',
            tips: ['For a personalized ceremony, give your officiant specific stories and memories.', 'Confirm they\'ll file the marriage license — not all do.', 'Have them confirm the legal name you\'ll use on the license.'],
            price: '$300–$1,500' },
          { id: 'videographer', text: 'Research and book a videographer',
            guidance: 'If video matters to you, book now — the best videographers fill up alongside photographers.',
            tips: ['Watch full films (40–90 min), not just trailers.', 'Cinematic vs. documentary style — know which you want before the call.'],
            price: '$2,000–$6,000' },
        ]},
      ],
    },

    // ── 9 months ──────────────────────────────────────────────────────────────
    {
      id: 'p4', label: '9 months out', title: 'Catering, florals & music', sub: 'About 9 months before the wedding',
      sections: [
        { label: 'Vendors', tasks: [
          { id: 'caterer', text: 'Book your caterer or confirm in-house catering',
            guidance: 'For venues with external caterers, confirm their approved vendor list first.',
            tips: ['Always do a tasting before signing.', 'Get dietary accommodation policies in writing.', 'Clarify: who provides linens, rentals, and staffing.'],
            price: '$75–$200/person', actions: [{ label: 'Search caterers →', prompt: 'Find wedding caterers near me' }] },
          { id: 'florist', text: 'Book your florist',
            guidance: 'Bring visual references — Pinterest boards, tear-outs, color swatches. Florists work best with a clear aesthetic brief.',
            tips: ['Ask what\'s in season — seasonal flowers cost 30–50% less.', 'Get a quote itemized by ceremony vs. reception florals.', 'Confirm what happens to florals at end of night — can guests take them?'],
            price: '$2,000–$10,000', actions: [{ label: 'Search florists →', prompt: 'Find wedding florists near me' }] },
          { id: 'music', text: 'Book your band or DJ',
            guidance: 'Live bands need more lead time, a larger stage, and sound check time.',
            tips: ['Ask for a do-not-play list option.', 'For bands: hear them live before booking, not just a recording.', 'Confirm: MC duties, how they handle song requests, and backup plan if sick.'],
            price: 'DJ: $1,500–$4,000 / Band: $4,000–$15,000' },
        ]},
      ],
    },

    // ── 8 months ──────────────────────────────────────────────────────────────
    {
      id: 'p5', label: '8 months out', title: 'Save-the-dates & registry', sub: 'About 8 months before the wedding',
      sections: [
        { label: 'Announcements', tasks: [
          ...(showTrad ? [{ id: 'stationer-selected', text: 'Choose your stationer and order samples',
            xsell: 'invitations-ordered',
            guidance: 'Order physical samples before placing a full order — paper and ink look very different on screen.',
            tips: ['Lead time for letterpress or foil: 6–8 weeks after proof approval.', 'Include postage costs — thick suites often need extra stamps.', 'Decide on a monogram or crest now if using one.'],
            price: '$2–$8 per suite', actions: [{ label: 'Browse stationers →', prompt: 'What should I look for in a wedding stationer?' }] }] : []),
          ...(showDig ? [{ id: 'digital-platform', text: 'Choose your digital invitation platform',
            xsell: 'save-date-digital',
            guidance: 'Most platforms offer free tiers that cover the basics. Set up your account and test the flow before sending.',
            tips: ['Test on both desktop and mobile before sending.', 'Set up RSVP tracking from day one.'],
            price: 'Free–$100' }] : []),
          { id: 'save-date-sent', text: 'Send save-the-dates',
            xsell: showTrad ? 'save-date-traditional' : 'save-date-digital',
            guidance: 'Save-the-dates are a heads-up, not a formal invitation. Keep them simple: date, city, website.',
            tips: ['Destination weddings: send 10–12 months out — many guests need to book flights.', 'Include your wedding website URL but hold the RSVP until invitations go out.'],
            price: 'Included in stationery or platform cost',
            ocr: true },
        ]},
        { label: 'Registry & travel', tasks: [
          { id: 'registry-created', text: 'Create your gift registry', xsell: 'registry-created',
            guidance: 'Set this up before save-the-dates go out — guests will look immediately.',
            tips: ['Include a range of price points ($25 to $500+).', 'Add a cash / honeymoon fund option.', 'One central registry link is easier than managing three separate ones.'],
            price: 'Free', actions: [{ label: 'Start a registry →', prompt: 'Help me think through what to put on a wedding registry' }] },
          { id: 'honeymoon-booked', text: 'Book honeymoon travel', xsell: 'honeymoon-booked',
            guidance: 'Peak-season international flights and hotels are best booked 8–10 months out. Don\'t leave this to the last minute.',
            tips: ['Check passport expiration — many countries require 6 months of validity after travel dates.', 'Consider travel insurance before paying any non-refundable deposits.'],
            price: 'Variable', actions: [{ label: 'Help me plan →', prompt: 'Help me choose a honeymoon destination' }] },
          { id: 'hotel-blocks', text: 'Reserve hotel room blocks for out-of-town guests',
            guidance: 'Negotiate a block at 2–3 price points so guests have options.',
            tips: ['Ask for an attrition clause — you don\'t want to pay for unused rooms.', 'Set a release date and remind guests 4 weeks before it expires.'],
            price: 'Free to arrange' },
        ]},
      ],
    },

    // ── 7 months ──────────────────────────────────────────────────────────────
    {
      id: 'p6', label: '7 months out', title: 'Menu & details', sub: 'About 7 months before the wedding',
      sections: [
        { label: 'Planning', tasks: [
          { id: 'menu-final', text: 'Finalize your catering menu',
            guidance: 'Collect all dietary restrictions from your guest list before finalizing courses.',
            tips: ['Build a vegetarian option into every course as standard.', 'Ask about late-night snack options — a crowd-pleaser for long receptions.', 'Confirm staffing ratio and whether gratuity is included in your quote.'],
            price: 'Included in caterer contract' },
          { id: 'wedding-website', text: 'Build and publish your wedding website',
            guidance: 'Your website should have: date, venue address, travel info, hotel blocks, and registry link.',
            tips: ['Include a FAQ page — it saves you dozens of texts.', 'Make the RSVP form go live only when invitations are out.'],
            price: 'Free–$50/year' },
          { id: 'transportation', text: 'Arrange transportation for the wedding party and guests',
            guidance: 'Shuttles and party buses book up fast on peak weekends.',
            tips: ['Map the route from ceremony to reception to hotels.', 'Confirm load capacity and confirm backup driver arrangements.'],
            price: '$500–$2,500' },
        ]},
      ],
    },

    // ── 6 months ──────────────────────────────────────────────────────────────
    {
      id: 'p7', label: '6 months out', title: 'Invitations', sub: 'About 6 months before the wedding',
      sections: [
        { label: 'Invitations', tasks: [
          ...(showTrad ? [{ id: 'invitations-ordered', text: 'Place your formal invitation order',
            guidance: 'Allow 6–8 weeks for printing, then time to address, stuff, and mail. Ordering now avoids any printing delays.',
            tips: ['Order 10–15% more than your guest count for extras and keepsakes.', 'Consider a calligrapher or addressing service — it elevates the suite significantly.', 'Weigh a fully assembled suite at the post office before buying stamps in bulk.'],
            price: 'Included in stationery order' }] : []),
          { id: 'vows-started', text: 'Begin writing personal vows if using them',
            guidance: 'Starting early takes the pressure off. Even a few notes now helps enormously.',
            tips: ['Aim for 1–2 minutes when read aloud.', 'Write to each other, not about each other.', 'Keep a copy with your officiant and one with your maid of honor / best man.'],
            price: 'Free' },
        ]},
      ],
    },

    // ── 4 months ──────────────────────────────────────────────────────────────
    {
      id: 'p8', label: '4 months out', title: 'Invitations out & license', sub: 'About 4 months before the wedding',
      sections: [
        { label: 'Invitations & RSVPs', tasks: [
          { id: 'invitations-sent', text: 'Mail formal invitations',
            guidance: 'Send 8–10 weeks before the wedding. Set your RSVP deadline 4 weeks before the wedding.',
            tips: ['Take a fully assembled suite to the post office — irregular shapes need hand-canceling.', 'Include a self-addressed stamped envelope to maximize response rate.'],
            price: 'Postage: $0.65–$1.50 per envelope' },
        ]},
        { label: 'Legal', tasks: [
          { id: 'license-research', text: 'Research marriage license requirements in your jurisdiction',
            guidance: 'Requirements and waiting periods vary by state and country. Know what\'s required before the month-of rush.',
            tips: ['Most licenses expire within 60–90 days — don\'t apply too early.', 'Both partners typically need to appear in person with valid ID.', 'Some states have a waiting period after application before the license is valid.'],
            price: '$25–$115 depending on state', actions: [{ label: 'Look up requirements →', prompt: 'What are the marriage license requirements in my state?' }] },
        ]},
      ],
    },

    // ── 2 months ──────────────────────────────────────────────────────────────
    {
      id: 'p9', label: '2 months out', title: 'RSVPs & logistics', sub: 'About 2 months before the wedding',
      sections: [
        { label: 'RSVPs', tasks: [
          { id: 'rsvps-tracked', text: 'Chase all outstanding RSVPs',
            guidance: 'Your RSVP deadline should be 4 weeks before the wedding — follow up on non-responses now.',
            tips: ['Assign a specific person to manage tracking — not the couple.', 'A direct text is more effective than a follow-up email.', 'Assume anyone who hasn\'t responded by your final deadline is not attending.'],
            price: 'Free' },
          { id: 'seating-chart', text: 'Build your seating chart once RSVPs close',
            guidance: 'Leave this until RSVPs are final — it\'s a moving target until then.',
            tips: ['Mix people who know each other with people who should.', 'Keep feuding family members on opposite sides of the room.'],
            price: 'Free' },
        ]},
        { label: 'Day-of planning', tasks: [
          { id: 'timeline', text: 'Build a detailed day-of timeline',
            guidance: 'Every vendor needs to receive this at least 3 weeks before the wedding.',
            tips: ['Build in buffer time — every transition takes longer than planned.', 'Include vendor arrival times, not just event start times.', 'Share the timeline with your wedding party and family leads.'],
            price: 'Free', actions: [{ label: 'Build a timeline →', prompt: 'Help me build a detailed wedding day timeline' }] },
          { id: 'license-obtained', text: 'Obtain your marriage license',
            guidance: 'Most licenses are valid for 60–90 days. Obtain yours during this window.',
            tips: ['Bring valid government-issued ID for both partners.', 'Confirm your officiant has what they need to sign and file.'],
            price: '$25–$115 depending on state' },
        ]},
      ],
    },

    // ── 1 month ───────────────────────────────────────────────────────────────
    {
      id: 'p10', label: '1 month out', title: 'Final confirmations', sub: 'About 1 month before the wedding',
      sections: [
        { label: 'Vendors', tasks: [
          { id: 'vendor-confirm', text: 'Confirm every vendor: timeline, logistics, and final payment',
            guidance: 'Reach every vendor by phone or email. Confirm arrival time, load-in, parking, and when final balance is due.',
            tips: ['Get every vendor\'s direct cell number — not just the main office line.', 'Send everyone the finalized day-of timeline.', 'Confirm tip expectations and prepare envelopes in advance.'],
            price: 'Free' },
          { id: 'final-count', text: 'Submit final headcount to your caterer',
            tips: ['Add 2–3 seats of buffer — last-minute plus-ones happen.'],
            price: 'Free' },
        ]},
        { label: 'Personal', tasks: [
          { id: 'payments', text: 'Settle all outstanding vendor balances',
            tips: ['Prepare tip envelopes labeled by vendor — assign someone else to distribute them on the day.'],
            price: 'Per contracts' },
          { id: 'rings-ready', text: 'Confirm both wedding rings are ready and with the right person',
            note: 'The best person or maid of honor typically holds both rings during the ceremony.' },
          { id: 'delegate', text: 'Designate a point person for day-of vendor questions',
            note: 'Not you. Pick someone calm who can field vendor questions so you never have to.' },
          { id: 'name-change', text: 'Research name change process if applicable',
            tips: ['Start with Social Security — all other agencies require an updated SS card first.', 'Passport takes 6–10 weeks for routine processing.'],
            price: '$0–$110', actions: [{ label: 'Name change guide →', prompt: 'Walk me through the legal name change process after marriage' }] },
        ]},
      ],
    },

    // ── Final week ────────────────────────────────────────────────────────────
    {
      id: 'p11', label: 'Final week', title: 'The home stretch', sub: 'One week before',
      sections: [
        { label: 'Last checks', tasks: [
          { id: 'emergency-kit', text: 'Pack a wedding day emergency kit',
            guidance: 'Give this to your maid of honor or a trusted family member to hold.',
            tips: ['Essentials: safety pins, clear nail polish, tide pen, pain reliever, mints, phone charger, fashion tape, blotting papers.'],
            price: '$20–$40' },
          { id: 'vendor-day-of', text: 'Send final day-of timeline to all vendors',
            note: 'Include your point person\'s phone number on every vendor\'s copy — not yours.' },
        ]},
        { label: 'Personal', tasks: [
          { id: 'breathe', text: 'Do something just for yourselves the day before',
            note: 'A walk, a favorite meal, an early night. You\'ve planned everything that can be planned.' },
        ]},
      ],
    },
  ];
}

// ── Render ────────────────────────────────────────────────────────────────────
function render() {
  renderTabs();
  renderChecklist();
  renderProgress();
}

function renderTabs() {
  const phases = buildPhases();
  document.getElementById('phase-tabs').innerHTML = phases.map(p => {
    const tasks = p.sections.flatMap(s => s.tasks);
    const allDone = tasks.length > 0 && tasks.every(t => state.done[t.id]);
    return `<button
      class="phase-tab ${p.id === state.activePhase ? 'active' : ''} ${allDone ? 'done-phase' : ''}"
      onclick="setPhase('${p.id}')">
      <span class="phase-dot"></span>${p.label}
    </button>`;
  }).join('');
}

function renderProgress() {
  const phases = buildPhases();
  const all = phases.flatMap(p => p.sections.flatMap(s => s.tasks));
  const total = all.length;
  const count = Object.keys(state.done).length;
  document.getElementById('progress-count').textContent = `${count} of ${total} complete`;
  document.getElementById('progress-fill').style.width = `${Math.round(count / total * 100)}%`;
}

function renderChecklist() {
  const phases = buildPhases();
  const phase = phases.find(p => p.id === state.activePhase);
  document.getElementById('checklist-body').innerHTML = `
    <div class="phase-header">
      <div class="phase-title">${phase.title}</div>
      <div class="phase-sub">${phase.sub}</div>
    </div>
    ${phase.sections.map(s => `
      <div class="section">
        <div class="section-label">${s.label}</div>
        ${s.tasks.map(renderTask).join('')}
      </div>`).join('')}`;
}

function renderTask(t) {
  const isDone     = !!state.done[t.id];
  const completer  = isDone ? state.done[t.id].by : null;
  const xsell      = t.xsell && XSELLS[t.xsell];
  const xsellShow  = isDone && xsell && !state.dismissed.has(t.id);
  const isExpanded = state.expanded.has(t.id);
  const hasDetail  = t.guidance || t.tips || t.actions;
  const showOCR    = t.ocr && !isDone;

  const ocrHTML = showOCR ? `
    <div class="ocr-widget visible">
      <div class="ocr-title">Import addresses automatically</div>
      <div class="ocr-options">
        <div class="ocr-opt" onclick="ocrAction('photo')">📸 Scan last year's cards</div>
        <div class="ocr-opt" onclick="ocrAction('csv')">📋 Upload a spreadsheet</div>
        <div class="ocr-opt" onclick="ocrAction('manual')">✍️ Enter manually</div>
      </div>
      <p class="ocr-hint">Photo a stack of envelopes or last year's Christmas cards — we'll extract names and addresses automatically.</p>
      ${state.collaborators.length ? `
        <div class="ocr-share">
          <div class="ocr-share-label">Ask someone to help with addresses</div>
          <div class="ocr-share-row">
            ${state.collaborators.map(c => `
              <div class="ocr-opt" onclick="nudgeCollab('${c.name}')">${c.name}</div>`).join('')}
          </div>
        </div>` : `
        <div class="ocr-share">
          <div class="ocr-share-label">Have someone helping with addresses?</div>
          <div class="ocr-share-row">
            <input class="ocr-share-input" placeholder="Their name or email" id="ocr-share-input">
            <button class="ocr-share-btn" onclick="inviteViaOCR()">Send link →</button>
          </div>
        </div>`}
    </div>` : '';

  return `
    <div class="task-wrap">
      <div class="task ${isDone ? 'done' : ''}" onclick="toggleTask('${t.id}')" id="task-${t.id}">
        <div class="task-check"></div>
        <div class="task-main">
          <div class="task-top">
            <div class="task-text">${t.text}</div>
            ${completer && completer !== 'you' ? `<span class="task-completer">${completer}</span>` : ''}
            ${hasDetail ? `<button class="expand-btn" onclick="toggleDetail(event,'${t.id}')">${isExpanded ? 'less ↑' : 'guide ↓'}</button>` : ''}
          </div>
          ${t.note && !isExpanded ? `<div class="task-note">${t.note}</div>` : ''}
        </div>
      </div>
      ${hasDetail ? `
        <div class="task-detail ${isExpanded ? 'open' : ''}" id="detail-${t.id}">
          ${t.guidance ? `<div class="detail-guidance">${t.guidance}</div>` : ''}
          ${t.tips ? `<ul class="detail-tips">${t.tips.map(tip => `<li>${tip}</li>`).join('')}</ul>` : ''}
          ${t.price ? `<div class="detail-price">Typical cost: ${t.price}</div>` : ''}
          ${(t.actions || []).map(a => `<button class="detail-action" onclick="detailAction(event,'${a.prompt}')">${a.label}</button>`).join('')}
        </div>` : ''}
      ${ocrHTML}
      ${xsell ? `
        <div class="xsell ${xsellShow ? 'visible' : ''}" id="xsell-${t.id}">
          <div class="xsell-icon">${xsell.icon}</div>
          <div class="xsell-body">
            <div class="xsell-partner">${xsell.partner}</div>
            <div class="xsell-headline">${xsell.headline}</div>
            <div class="xsell-why">${xsell.why}</div>
            <button class="xsell-cta" onclick="xsellClick(event,'${t.xsell}')">${xsell.cta}</button>
            <button class="xsell-dismiss" onclick="dismissXsell(event,'${t.id}')">dismiss</button>
          </div>
        </div>` : ''}
    </div>`;
}

// ── Interactions ──────────────────────────────────────────────────────────────
function toggleTask(id) {
  if (state.done[id]) {
    delete state.done[id];
  } else {
    state.done[id] = { by: 'you' };
  }
  render();
}

function toggleDetail(e, id) {
  e.stopPropagation();
  state.expanded.has(id) ? state.expanded.delete(id) : state.expanded.add(id);
  render();
}

function dismissXsell(e, id) {
  e.stopPropagation();
  state.dismissed.add(id);
  render();
}

function xsellClick(e, key) {
  e.stopPropagation();
  const x = XSELLS[key];
  if (x) window.open('#', '_blank'); // Replace with real partner URL
}

function detailAction(e, prompt) {
  e.stopPropagation();
  // Integrates with the chatbot: open chat with this prompt
  sessionStorage.setItem('chatPrompt', prompt);
  window.location.href = 'index.html';
}

function ocrAction(type) {
  const msgs = {
    photo:  'Walk me through scanning and importing mailing addresses from photos of envelopes or Christmas cards',
    csv:    'Help me format a CSV of guest names and addresses for a wedding guest list',
    manual: 'Help me build a wedding guest list and address spreadsheet from scratch',
  };
  sessionStorage.setItem('chatPrompt', msgs[type]);
  window.location.href = 'index.html';
}

function nudgeCollab(name) {
  sessionStorage.setItem('chatPrompt',
    `Draft a quick message to ${name} asking them to help add guest addresses to the wedding checklist`);
  window.location.href = 'index.html';
}

function inviteViaOCR() {
  const inp = document.getElementById('ocr-share-input');
  const name = inp ? inp.value.trim() || 'them' : 'them';
  sessionStorage.setItem('chatPrompt',
    `Draft a short message inviting ${name} to help with the wedding guest address list`);
  window.location.href = 'index.html';
}

function setPhase(id) {
  state.activePhase = id;
  render();
}

// ── Init ──────────────────────────────────────────────────────────────────────
render();

// Unlock Results nav tab if planning session exists
(function () {
  const link = document.getElementById('nav-results-link');
  if (link && sessionStorage.getItem('planningResults')) {
    link.classList.remove('disabled');
  }
})();
