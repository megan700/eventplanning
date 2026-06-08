from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


class VendorCategory(str, Enum):
    VENUE = "venue"
    CATERER = "caterer"
    FLORIST = "florist"
    PHOTOGRAPHER = "photographer"
    # Cross-sell categories
    DJ = "dj"
    VIDEOGRAPHER = "videographer"
    BAKER = "baker"
    HAIR_MAKEUP = "hair_makeup"
    TRANSPORTATION = "transportation"


class Vendor(BaseModel):
    """A single vendor scraped from Google Maps."""

    name: str
    category: VendorCategory
    address: str
    rating: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    review_count: Optional[int] = Field(default=None, ge=0)
    price_level: Optional[str] = Field(
        default=None,
        description="Google Maps price indicator: '$', '$$', '$$$', or '$$$$'",
    )
    google_maps_url: Optional[str] = None
    phone: Optional[str] = None
    website: Optional[str] = None


class RankedVendor(Vendor):
    """A vendor after the LLM ranking pass, with a reason for inclusion."""

    rank: int
    reason: str = Field(
        description="One-sentence explanation of why this vendor fits the intake criteria"
    )


class CrossSellSuggestion(BaseModel):
    """A cross-sell recommendation with scraped vendor options."""
    category: VendorCategory
    hook: str = Field(description="One-sentence pitch for why the couple needs this vendor")
    vendors: list[RankedVendor] = Field(default_factory=list)


class PlanningResults(BaseModel):
    """Final output returned to the frontend after the full agent run."""

    intake_summary: str = Field(
        description="LLM-generated one-paragraph summary of the wedding requirements"
    )
    venues: list[RankedVendor]
    caterers: list[RankedVendor]
    florists: list[RankedVendor]
    photographers: list[RankedVendor]
    estimated_budget_breakdown: dict[str, int] = Field(
        description="Rough budget split by category in USD"
    )
    cross_sell_suggestions: list[CrossSellSuggestion] = Field(
        default_factory=list,
        description="Additional vendor categories the couple hasn't planned for yet"
    )
