"""
models/intake.py

WeddingIntake — structured output of the conversational intake flow.

Key changes from v1:
  - wedding_date replaced by DatePreference (supports exact date OR season + year)
  - requires_house_of_worship: bool — set by the NLP parser when religious
    background implies a ceremony in a sacred space
  - venue_count: int — 1 (single venue) or 2 (ceremony + separate reception)
  - ceremony_location / reception_location split when venue_count == 2
  - style, indoor_outdoor, catering_preference are now free strings —
    the NLP parser extracts intent from conversational input rather than
    enforcing an enum
"""

from pydantic import BaseModel, Field
from typing import Optional

from models.pinterest import StyleSignals


class DatePreference(BaseModel):
    """
    Flexible date representation.
    Exactly one of (exact_date, season) will be set.
    """
    exact_date: Optional[str] = Field(
        default=None,
        description="ISO date string YYYY-MM-DD if the couple has a firm date."
    )
    season: Optional[str] = Field(
        default=None,
        description=(
            "Season preference when no firm date is set. "
            "E.g. 'summer', 'late summer', 'early fall', 'spring'."
        )
    )
    year: Optional[int] = Field(
        default=None,
        description="Target year, used with season or as a loose constraint."
    )
    flexible: bool = Field(
        default=True,
        description="True if the couple is open to adjusting the date."
    )

    @property
    def human_readable(self) -> str:
        if self.exact_date:
            return self.exact_date
        parts = []
        if self.season:
            parts.append(self.season)
        if self.year:
            parts.append(str(self.year))
        base = " ".join(parts) if parts else "flexible"
        if self.flexible and parts:
            base += " (flexible)"
        return base


class WeddingIntake(BaseModel):
    """
    Structured output of the conversational intake flow.
    Populated incrementally by the NLP parser as the conversation progresses.
    """

    # ── Location ──────────────────────────────────────────────────────────────
    location: str = Field(
        description=(
            "Primary city/region for the wedding. Used as the base for all scraper queries. "
            "E.g. 'Austin, TX' or 'Napa Valley, CA'."
        )
    )

    # ── Venue ─────────────────────────────────────────────────────────────────
    venue_count: int = Field(
        default=1,
        description=(
            "Number of distinct venues needed. 1 = single venue for ceremony + reception. "
            "2 = separate ceremony venue (often a house of worship) and reception venue."
        )
    )
    requires_house_of_worship: bool = Field(
        default=False,
        description=(
            "True when the religious background requires the ceremony to take place "
            "in a consecrated space (church, synagogue, mosque, mandir, etc.). "
            "When True, venue_count is set to 2 and the scraper runs separate "
            "searches for ceremony venue and reception venue."
        )
    )
    ceremony_location_note: Optional[str] = Field(
        default=None,
        description=(
            "Freeform description of the ceremony venue preference. "
            "E.g. 'Catholic church in Austin' or 'traditional Hindu mandir'."
        )
    )
    reception_location_note: Optional[str] = Field(
        default=None,
        description=(
            "Freeform description of the reception venue preference. "
            "E.g. 'outdoor vineyard' or 'modern downtown ballroom'."
        )
    )

    # ── Guests & budget ───────────────────────────────────────────────────────
    guest_count: int = Field(
        description="Approximate number of guests.", ge=1, le=2000
    )
    budget_usd: int = Field(
        description="Total wedding budget in USD.", ge=1000
    )

    # ── Timing ────────────────────────────────────────────────────────────────
    date_preference: Optional[DatePreference] = Field(
        default=None,
        description="When the couple wants to get married. Supports exact date or season + year."
    )

    # ── Style & catering ──────────────────────────────────────────────────────
    style: Optional[str] = Field(
        default=None,
        description=(
            "Wedding style in the couple's own words. "
            "E.g. 'rustic barn', 'modern minimalist', 'black-tie garden party'."
        )
    )
    indoor_outdoor: Optional[str] = Field(
        default=None,
        description="Venue setting preference. E.g. 'outdoor', 'indoor', 'mix of both'."
    )
    catering_preference: Optional[str] = Field(
        default=None,
        description=(
            "Catering style in the couple's own words. "
            "E.g. 'seated dinner', 'food stations', 'cocktail party vibe'."
        )
    )

    # ── Religion & diet ───────────────────────────────────────────────────────
    religious_background: Optional[str] = Field(
        default=None,
        description=(
            "Religious or cultural background. Used to infer dietary rules, "
            "house-of-worship requirements, and ceremony constraints."
        )
    )
    dietary_restrictions: list[str] = Field(
        default_factory=list,
        description="Explicit dietary requirements. E.g. ['halal', 'vegan', 'nut-free']."
    )

    # ── Freeform ──────────────────────────────────────────────────────────────
    extra_notes: Optional[str] = Field(
        default=None,
        description="Any additional preferences, special requests, or context."
    )

    # ── Pinterest style signals ────────────────────────────────────────────────
    pinterest_url: Optional[str] = Field(
        default=None,
        description="Public Pinterest board URL, if the couple shared one."
    )
    style_signals: Optional[StyleSignals] = Field(
        default=None,
        description="Style signals extracted from the Pinterest board via Claude Vision."
    )
