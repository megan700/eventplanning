"""
scrapers/venues.py

Venue scraping with multi-location support.

When intake.venue_count == 2 (religious ceremony requiring a house of worship),
this module runs two separate Google Maps searches:

  1. CeremonyVenueScraper  — searches for the appropriate house of worship
     based on religious_background (e.g. "Catholic churches in Austin TX")

  2. ReceptionVenueScraper — searches for the reception venue based on style
     and indoor_outdoor preference

When venue_count == 1, only ReceptionVenueScraper runs (single-venue wedding).

Both scrapers extend BaseScraper. The orchestrator calls scrape_venues()
which returns a VenueResults dataclass with .ceremony and .reception lists.
"""

from dataclasses import dataclass, field

from models.intake import WeddingIntake
from models.vendor import Vendor, VendorCategory
from scrapers.base import BaseScraper


# Maps religious background to the correct venue search term
_WORSHIP_SEARCH: dict[str, str] = {
    "catholic":           "Catholic church wedding venue",
    "roman catholic":     "Catholic church wedding venue",
    "orthodox christian": "Orthodox Christian church",
    "greek orthodox":     "Greek Orthodox church",
    "eastern orthodox":   "Orthodox Christian church",
    "jewish":             "synagogue wedding venue",
    "orthodox jewish":    "Orthodox synagogue",
    "conservative jewish":"Conservative synagogue",
    "muslim":             "mosque wedding nikah venue",
    "islam":              "mosque nikah ceremony venue",
    "hindu":              "Hindu temple wedding mandap",
    "hinduism":           "Hindu temple wedding mandap",
    "sikh":               "Sikh Gurdwara wedding venue",
    "sikhism":            "Sikh Gurdwara Anand Karaj",
    "buddhist":           "Buddhist temple wedding ceremony",
}


@dataclass
class VenueResults:
    ceremony: list[Vendor] = field(default_factory=list)
    reception: list[Vendor] = field(default_factory=list)

    @property
    def all_venues(self) -> list[Vendor]:
        return self.ceremony + self.reception


class CeremonyVenueScraper(BaseScraper):
    """Searches for a house-of-worship ceremony venue."""

    category = VendorCategory.VENUE

    @property
    def _search_query(self) -> str:
        religion = (self.intake.religious_background or "").lower().strip()
        base_term = _WORSHIP_SEARCH.get(religion, "wedding ceremony venue")
        note = self.intake.ceremony_location_note or ""
        if note:
            return f"{note} in {self.intake.location}"
        return f"{base_term} in {self.intake.location}"


class ReceptionVenueScraper(BaseScraper):
    """Searches for a reception (or single-venue) wedding venue."""

    category = VendorCategory.VENUE

    @property
    def _search_query(self) -> str:
        note = self.intake.reception_location_note or ""
        if note:
            return f"{note} wedding venue in {self.intake.location}"
        style_hint = f"{self.intake.style} " if self.intake.style else ""
        return f"{style_hint}wedding venue in {self.intake.location}"


async def scrape_venues(intake: WeddingIntake) -> VenueResults:
    """
    Entry point called by the orchestrator.
    Returns a VenueResults with separate ceremony and reception lists.
    When venue_count == 1, only reception is populated.
    """
    import asyncio

    results = VenueResults()

    if intake.venue_count == 2 and intake.requires_house_of_worship:
        ceremony_scraper = CeremonyVenueScraper(intake)
        reception_scraper = ReceptionVenueScraper(intake)
        results.ceremony, results.reception = await asyncio.gather(
            ceremony_scraper.scrape(),
            reception_scraper.scrape(),
        )
    else:
        reception_scraper = ReceptionVenueScraper(intake)
        results.reception = await reception_scraper.scrape()

    return results
