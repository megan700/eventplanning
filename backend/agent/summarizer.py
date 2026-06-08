"""
Summarizer — single Anthropic API call to rank vendors and generate cross-sell suggestions.
"""

import asyncio
import json
import os
import logging
from typing import Optional

import anthropic

from models.intake import WeddingIntake
from models.vendor import (
    Vendor, RankedVendor, PlanningResults, CrossSellSuggestion, VendorCategory,
)
from scrapers.venues import VenueResults

logger = logging.getLogger(__name__)

MODEL = "claude-opus-4-7"
TOP_N = 3

# Human-readable labels and pitches used in the cross-sell prompt
_CROSS_SELL_META = {
    "dj":             ("DJ / Band",        "Live music or a DJ sets the tone for the entire reception."),
    "videographer":   ("Videographer",     "A wedding film lets you relive the day for years to come."),
    "baker":          ("Wedding Cake",     "A custom cake is a centrepiece — and a delicious one."),
    "hair_makeup":    ("Hair & Makeup",    "Professional styling ensures you look flawless in every photo."),
    "transportation": ("Transportation",  "Coordinated transport keeps guests relaxed between venues."),
}


def _vendors_to_dict(vendors: list[Vendor]) -> list[dict]:
    return [v.model_dump() for v in vendors]


def _build_prompt(
    intake: WeddingIntake,
    venue_results: VenueResults,
    caterers: list[Vendor],
    florists: list[Vendor],
    photographers: list[Vendor],
    cross_sell_raw: dict[str, list[Vendor]],
    advisory_constraints: str,
) -> str:

    date_str = intake.date_preference.human_readable if intake.date_preference else "flexible"

    if intake.venue_count == 2:
        venue_section = {
            "note": "This wedding requires TWO venues — a ceremony venue and a separate reception venue. Rank each separately.",
            "ceremony_venues": _vendors_to_dict(venue_results.ceremony),
            "reception_venues": _vendors_to_dict(venue_results.reception),
        }
    else:
        venue_section = {"venues": _vendors_to_dict(venue_results.reception)}

    vendor_json = {
        "venues": venue_section,
        "caterers": _vendors_to_dict(caterers),
        "florists": _vendors_to_dict(florists),
        "photographers": _vendors_to_dict(photographers),
    }

    cross_sell_json = {
        key: _vendors_to_dict(vendors)
        for key, vendors in cross_sell_raw.items()
        if vendors
    }

    constraint_block = ""
    if advisory_constraints:
        constraint_block = f"""
## Non-negotiable constraints
{advisory_constraints}
Vendors that conflict with these must be excluded entirely — not recommended with a caveat.
"""

    pinterest_block = ""
    if intake.style_signals:
        s = intake.style_signals
        pinterest_block = f"""
## Pinterest board aesthetic (use this to sharpen vendor selection)
- Mood: {s.mood}
- Style keywords: {', '.join(s.keywords)}
- Color palette: {', '.join(s.palette)}
- Aesthetic summary: {s.aesthetic_summary}
Prioritize vendors whose portfolio and style match this aesthetic. Mention the aesthetic fit in your per-vendor reasons.
"""

    venue_schema = (
        """
  "ceremony_venues": [ { "rank": 1, "reason": "...", ...Vendor fields } ],
  "reception_venues": [ { "rank": 1, "reason": "...", ...Vendor fields } ],"""
        if intake.venue_count == 2
        else """
  "venues": [ { "rank": 1, "reason": "...", ...Vendor fields } ],"""
    )

    cross_sell_keys = list(cross_sell_json.keys())
    cross_sell_schema = json.dumps([
        {
            "category": k,
            "hook": "one sentence on why this couple specifically needs this",
            "vendors": [{"rank": 1, "reason": "...", "name": "...", "category": k,
                         "address": "...", "rating": 4.8, "review_count": 120,
                         "price_level": "$$", "google_maps_url": "..."}],
        }
        for k in cross_sell_keys[:3]
    ], indent=2)

    return f"""You are a wedding planning assistant. Rank vendors and generate cross-sell suggestions.
{pinterest_block}
## Wedding details
- Location: {intake.location}
- Guests: {intake.guest_count}
- Budget: ${intake.budget_usd:,}
- Date: {date_str}
- Style: {intake.style or 'not specified'}
- Catering preference: {intake.catering_preference or 'not specified'}
- Religion: {intake.religious_background or 'none'}
- Dietary requirements: {', '.join(intake.dietary_restrictions) or 'none'}
- Venue arrangement: {'separate ceremony + reception venues' if intake.venue_count == 2 else 'single venue'}
- Extra notes: {intake.extra_notes or 'none'}
{constraint_block}
## Core vendors to rank
{json.dumps(vendor_json, indent=2)}

## Cross-sell vendors (pick the 3 most relevant categories)
These are additional vendor types the couple hasn't explicitly planned for.
Select the top 2 vendors from each category you choose, and write a compelling
one-sentence hook explaining why this couple specifically needs this vendor.
Only include a category if you have vendors for it.
{json.dumps(cross_sell_json, indent=2)}

## Instructions
1. Write a one-paragraph summary of the wedding requirements.
2. Select top {TOP_N} vendors per core category matching the couple's needs.
3. One sentence per vendor explaining why it fits.
4. Suggest a budget breakdown.
5. Pick the 3 most relevant cross-sell categories from the cross-sell vendors above.
   For each, write a hook and pick 2 top vendors.

Respond ONLY with valid JSON, no markdown:
{{
  "intake_summary": "string",{venue_schema}
  "caterers": [...],
  "florists": [...],
  "photographers": [...],
  "estimated_budget_breakdown": {{
    "ceremony_venue": int or null,
    "reception_venue": int,
    "catering": int,
    "florals": int,
    "photography": int,
    "other": int
  }},
  "cross_sell_suggestions": {cross_sell_schema}
}}"""


async def rank_and_summarize(
    intake: WeddingIntake,
    venue_results: VenueResults,
    caterers: list[Vendor],
    florists: list[Vendor],
    photographers: list[Vendor],
    cross_sell_raw: Optional[dict[str, list[Vendor]]] = None,
    advisory_constraints: str = "",
) -> PlanningResults:
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    cross_sell_raw = cross_sell_raw or {}

    prompt = _build_prompt(
        intake, venue_results, caterers, florists, photographers,
        cross_sell_raw, advisory_constraints,
    )

    message = await asyncio.to_thread(
        client.messages.create,
        model=MODEL,
        max_tokens=3500,
        messages=[{"role": "user", "content": prompt}],
    )

    data = json.loads(message.content[0].text)

    def parse_ranked(items: list[dict], category: VendorCategory) -> list[RankedVendor]:
        out = []
        for item in items:
            item["category"] = category.value
            out.append(RankedVendor(**item))
        return out

    if intake.venue_count == 2:
        venues = (
            parse_ranked(data.get("ceremony_venues", []), VendorCategory.VENUE) +
            parse_ranked(data.get("reception_venues", []), VendorCategory.VENUE)
        )
    else:
        venues = parse_ranked(data.get("venues", []), VendorCategory.VENUE)

    cross_sell_suggestions: list[CrossSellSuggestion] = []
    for item in data.get("cross_sell_suggestions", []):
        try:
            cat_str = item["category"]
            category = VendorCategory(cat_str)
            vendors = parse_ranked(item.get("vendors", []), category)
            cross_sell_suggestions.append(CrossSellSuggestion(
                category=category,
                hook=item.get("hook", ""),
                vendors=vendors,
            ))
        except Exception as exc:
            logger.warning("Skipping malformed cross-sell item: %s", exc)

    return PlanningResults(
        intake_summary=data["intake_summary"],
        venues=venues,
        caterers=parse_ranked(data["caterers"], VendorCategory.CATERER),
        florists=parse_ranked(data["florists"], VendorCategory.FLORIST),
        photographers=parse_ranked(data["photographers"], VendorCategory.PHOTOGRAPHER),
        estimated_budget_breakdown=data["estimated_budget_breakdown"],
        cross_sell_suggestions=cross_sell_suggestions,
    )
