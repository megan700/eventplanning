"""
agent/parser.py

Conversational intake parser powered by Claude Haiku.

Replaces the old rule-based STEPS state machine with a two-function approach:

  extract_fields(conversation_history) -> IntakeUpdate
    Reads the full conversation so far and extracts whatever structured fields
    it can populate. Returns a partial WeddingIntake (only populated fields).
    Called after every user message.

  next_question(conversation_history, intake_so_far) -> str
    Generates the next natural question to ask, given what's already known.
    Returns None when all required fields are collected.
    Keeps the conversation flowing without rigid ordering.

Model choice: claude-haiku-4-5 for both calls.
  - Extract: ~200 input tokens + ~150 output tokens per turn ≈ $0.0002/turn
  - Question: ~300 input tokens + ~80 output tokens per turn ≈ $0.0003/turn
  - Total per completed intake (≈10 turns): ~$0.005 — negligible vs. the
    Opus summarizer call and the scraping infra cost.

Multi-location logic:
  When religious_background implies a house-of-worship ceremony requirement,
  extract_fields sets requires_house_of_worship=True and venue_count=2.
  The parser also asks the couple to confirm this rather than silently
  assuming — a Muslim couple might be having a civil ceremony and a
  separate nikah at home, for example.
"""

import json
import os
import logging
from typing import Optional

import anthropic

from models.intake import WeddingIntake, DatePreference

logger = logging.getLogger(__name__)

# Haiku for cheap, fast parsing
_HAIKU = "claude-haiku-4-5-20251001"

# Religions that typically require the ceremony in a consecrated space.
# We detect these and prompt the user to confirm, rather than assuming.
HOUSE_OF_WORSHIP_RELIGIONS = {
    "catholic", "roman catholic",
    "orthodox christian", "greek orthodox", "eastern orthodox",
    "jewish", "orthodox jewish", "conservative jewish",
    "muslim", "islam",
    "hindu", "hinduism",
    "sikh", "sikhism",
    "buddhist",  # Temple ceremonies are common but not universal
}

# Required fields — intake is complete when all of these are populated
REQUIRED_FIELDS = [
    "location",
    "guest_count",
    "budget_usd",
    "date_preference",
    "style",
    "catering_preference",
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract_fields(
    conversation_history: list[dict],
    current_intake: Optional[dict] = None,
) -> dict:
    """
    Parse the conversation and return a dict of newly extracted or updated
    intake fields. Merges with current_intake — only returns fields that
    have changed or been newly populated.

    Returns a plain dict (not a WeddingIntake) so callers can merge
    incrementally without losing existing fields.
    """
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    prompt = _build_extract_prompt(conversation_history, current_intake or {})

    response = client.messages.create(
        model=_HAIKU,
        max_tokens=600,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = response.content[0].text.strip()

    try:
        extracted = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Parser returned non-JSON: %s", raw[:200])
        return {}

    # Post-process: infer house-of-worship requirement from religion
    religion = extracted.get("religious_background") or (current_intake or {}).get("religious_background")
    if religion and religion.lower() in HOUSE_OF_WORSHIP_RELIGIONS:
        # Only set if not already explicitly resolved by the user
        if not (current_intake or {}).get("venue_count"):
            extracted["requires_house_of_worship"] = True
            extracted["venue_count"] = 2

    # Coerce DatePreference dict into model
    if "date_preference" in extracted and isinstance(extracted["date_preference"], dict):
        pass  # Kept as dict; WeddingIntake constructor handles coercion

    return extracted


def next_question(
    conversation_history: list[dict],
    intake_so_far: dict,
) -> Optional[str]:
    """
    Generate the next natural question, or return None if intake is complete.
    Returns None to signal the pipeline can proceed.
    """
    missing = _missing_fields(intake_so_far)
    if not missing:
        return None

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    prompt = _build_question_prompt(conversation_history, intake_so_far, missing)

    response = client.messages.create(
        model=_HAIKU,
        max_tokens=120,
        messages=[{"role": "user", "content": prompt}],
    )

    return response.content[0].text.strip()


def is_complete(intake: dict) -> bool:
    """True when all required fields are populated."""
    return not _missing_fields(intake)


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

_EXTRACT_SYSTEM = """You are a structured data extractor for a wedding planning service.
Extract wedding details from a conversation and return ONLY a valid JSON object.
No explanation, no markdown, no preamble — just the JSON object.

Extract only fields explicitly mentioned. Do not infer or guess unmentioned fields.
For ambiguous answers, extract what is most likely intended.

JSON schema (all fields optional — only include what was mentioned):
{
  "location": "string — city/region",
  "guest_count": integer,
  "budget_usd": integer,
  "date_preference": {
    "exact_date": "YYYY-MM-DD or null",
    "season": "spring|summer|late summer|early fall|fall|winter or null",
    "year": integer or null,
    "flexible": boolean
  },
  "style": "string — their words, e.g. 'rustic barn' or 'modern minimalist'",
  "indoor_outdoor": "string — their words, e.g. 'outdoor' or 'mix of both'",
  "catering_preference": "string — their words",
  "religious_background": "string — religion name or null",
  "dietary_restrictions": ["array of strings"],
  "ceremony_location_note": "string — if they specify a ceremony venue type",
  "reception_location_note": "string — if they specify a reception venue type",
  "extra_notes": "string — anything else relevant"
}

Season mapping:
  - "summer 2028", "next summer", "summer" → season: "summer"
  - "late summer", "August-ish" → season: "late summer"
  - "early fall", "September" → season: "early fall"
  - "spring" → season: "spring"
  - A specific date → exact_date, not season

Budget parsing:
  - "$30k", "thirty thousand", "around 30,000" → 30000
  - "between 20 and 40k" → 30000 (midpoint)
  - "under 50k" → 45000 (conservative estimate)

Guest count:
  - "about 100", "roughly 80-100" → 90 (midpoint)
  - "small wedding, maybe 30" → 30
"""


def _build_extract_prompt(history: list[dict], current: dict) -> str:
    convo = "\n".join(
        f"{m['role'].upper()}: {m['content']}"
        for m in history[-12:]  # Last 12 turns — keeps tokens bounded
    )
    return f"""{_EXTRACT_SYSTEM}

Current known fields (do not re-extract these unless the user explicitly corrected them):
{json.dumps(current, indent=2)}

Conversation:
{convo}

Return updated/new fields only as JSON:"""


_QUESTION_SYSTEM = """You are a warm, professional wedding planning assistant.
Your job is to ask the ONE most natural next question to gather missing information.

Rules:
- Ask exactly one question per response
- Sound like a thoughtful human planner, not a form
- Reference what you already know to make the question feel personal
- If religion implies a house-of-worship ceremony, confirm this naturally:
  e.g. "Since you mentioned a Catholic ceremony, you'll likely want a church for the
  ceremony itself — are you thinking a separate reception venue, or is there a church
  with its own hall you have in mind?"
- For date, accept any form: "summer 2028 works", "June 14th", "we're flexible"
- Do not list options or give examples unless the user seems stuck
- Keep it under 2 sentences
"""


def _build_question_prompt(history: list[dict], intake: dict, missing: list[str]) -> str:
    convo = "\n".join(
        f"{m['role'].upper()}: {m['content']}"
        for m in history[-8:]
    )
    # Prioritize what to ask about
    priority = _priority_field(missing, intake)
    return f"""{_QUESTION_SYSTEM}

Known so far: {json.dumps(intake, indent=2)}
Still needed (in rough priority order): {missing}
Focus on asking about: {priority}

Recent conversation:
{convo}

Next question:"""


def _missing_fields(intake: dict) -> list[str]:
    missing = []
    for field in REQUIRED_FIELDS:
        val = intake.get(field)
        if val is None or val == "" or val == []:
            missing.append(field)

    # If religion implies two venues, confirm venue_count is resolved
    religion = (intake.get("religious_background") or "").lower()
    if religion in HOUSE_OF_WORSHIP_RELIGIONS:
        if intake.get("venue_count") is None:
            missing.append("venue_confirmation")

    return missing


def _priority_field(missing: list[str], intake: dict) -> str:
    """Return the single highest-priority missing field to ask about next."""
    order = [
        "location",
        "guest_count",
        "budget_usd",
        "date_preference",
        "religious_background",
        "venue_confirmation",
        "style",
        "catering_preference",
        "dietary_restrictions",
    ]
    for f in order:
        if f in missing:
            return f
    return missing[0]
