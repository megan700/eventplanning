"""
Base scraper class.

All category scrapers extend this. Subclasses only need to implement
`_search_query` (what to type into Google Maps) and optionally override
`_parse_vendor` if a category needs custom field extraction.

Playwright is used in headless mode. We scrape Google Maps search results
rather than calling the Places API, so no API key is required.
"""

import asyncio
import re
from abc import ABC, abstractmethod

from playwright.async_api import async_playwright, Page, Locator

from models.intake import WeddingIntake
from models.vendor import Vendor, VendorCategory


# Maximum vendors to collect per category. Keeping this modest reduces
# scrape time and the number of tokens sent to the summarizer.
MAX_RESULTS = 10

# How long to wait (ms) for Google Maps result cards to appear.
RESULTS_TIMEOUT_MS = 15_000


class BaseScraper(ABC):
    """Async Google Maps scraper base class."""

    category: VendorCategory  # Must be set by subclass

    def __init__(self, intake: WeddingIntake) -> None:
        self.intake = intake

    @property
    @abstractmethod
    def _search_query(self) -> str:
        """
        Return the Google Maps search string for this category.
        The query should be specific enough to surface relevant vendors
        but generic enough to return many results.

        Example: 'wedding venues in Austin TX'
        """

    async def scrape(self) -> list[Vendor]:
        """Entry point. Returns a list of Vendor objects."""
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            page = await browser.new_page()
            try:
                vendors = await self._run(page)
            finally:
                await browser.close()
        return vendors

    async def _run(self, page: Page) -> list[Vendor]:
        url = (
            "https://www.google.com/maps/search/"
            + self._search_query.replace(" ", "+")
        )
        await page.goto(url, wait_until="domcontentloaded")

        # Wait for result cards to load
        result_selector = 'div[role="feed"] > div[jsaction]'
        try:
            await page.wait_for_selector(result_selector, timeout=RESULTS_TIMEOUT_MS)
        except Exception:
            return []

        # Scroll to load more results
        await self._scroll_results(page)

        cards: list[Locator] = await page.locator(result_selector).all()
        vendors: list[Vendor] = []

        for card in cards[:MAX_RESULTS]:
            vendor = await self._parse_card(card)
            if vendor:
                vendors.append(vendor)

        return vendors

    async def _scroll_results(self, page: Page, scrolls: int = 4) -> None:
        """Scroll the results panel to trigger lazy-loading of more cards."""
        feed = page.locator('div[role="feed"]')
        for _ in range(scrolls):
            await feed.evaluate("el => el.scrollBy(0, 800)")
            await asyncio.sleep(0.8)

    async def _parse_card(self, card: Locator) -> Vendor | None:
        """
        Extract vendor fields from a single result card.
        Returns None if the card cannot be parsed (e.g. it's an ad or separator).
        """
        try:
            name = await card.locator("a.hfpxzc").get_attribute("aria-label")
            if not name:
                return None

            google_maps_url = await card.locator("a.hfpxzc").get_attribute("href")
            address = await self._safe_text(card, 'div[class*="W4Efsd"] span:last-child')
            rating_text = await self._safe_text(card, 'span[role="img"]')
            rating = self._parse_rating(rating_text)
            review_text = await self._safe_text(card, 'span[aria-label*="review"]')
            review_count = self._parse_review_count(review_text)
            price_text = await self._safe_text(card, 'span[aria-label*="Price"]')

            return Vendor(
                name=name,
                category=self.category,
                address=address or "",
                rating=rating,
                review_count=review_count,
                price_level=price_text or None,
                google_maps_url=google_maps_url,
            )
        except Exception:
            return None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    async def _safe_text(locator: Locator, selector: str) -> str | None:
        """Return inner text of the first matching child, or None."""
        try:
            return await locator.locator(selector).first.inner_text(timeout=1000)
        except Exception:
            return None

    @staticmethod
    def _parse_rating(text: str | None) -> float | None:
        if not text:
            return None
        match = re.search(r"[\d.]+", text)
        return float(match.group()) if match else None

    @staticmethod
    def _parse_review_count(text: str | None) -> int | None:
        if not text:
            return None
        match = re.search(r"[\d,]+", text)
        return int(match.group().replace(",", "")) if match else None
