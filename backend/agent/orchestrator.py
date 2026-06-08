"""
Orchestrator — controls the end-to-end planning workflow.

Steps:
  1. Receive a validated WeddingIntake.
  2. Run constraint checks — hard blocks abort, advisories pass through.
  3. Dispatch scrapers concurrently:
       - If venue_count == 2: CeremonyVenueScraper + ReceptionVenueScraper run in parallel
       - If venue_count == 1: ReceptionVenueScraper only
       - Caterer, florist, photographer scrapers always run
  4. Pass raw results + advisory constraints to the summarizer (single LLM call).
  5. Return PlanningResults to the API layer.
"""

import asyncio
import logging

from models.intake import WeddingIntake
from models.vendor import PlanningResults
from scrapers.venues import scrape_venues
from scrapers.vendors import (
    CatererScraper, FloristScraper, PhotographerScraper,
    DJScraper, VideographerScraper, BakerScraper,
    HairMakeupScraper, TransportationScraper,
)
from agent.constraints import check_intake
from agent.summarizer import rank_and_summarize

logger = logging.getLogger(__name__)


class ConstraintViolationError(Exception):
    def __init__(self, violations: list[dict]):
        self.violations = violations
        super().__init__("One or more hard constraints violated")


async def run_planning_pipeline(intake: WeddingIntake) -> PlanningResults:
    logger.info(
        "Pipeline start — location=%s venue_count=%d house_of_worship=%s",
        intake.location, intake.venue_count, intake.requires_house_of_worship,
    )

    # 1. Constraint check
    constraint_result = check_intake(intake)
    if constraint_result.is_blocked:
        raise ConstraintViolationError([
            {"message": c.message, "suggestion": c.suggestion}
            for c in constraint_result.hard_blocks
        ])

    # 2. Scrape concurrently — core vendors + cross-sell categories in one gather
    (
        venue_results,
        caterers,
        florists,
        photographers,
        djs,
        videographers,
        bakers,
        hair_makeup,
        transportation,
    ) = await asyncio.gather(
        scrape_venues(intake),
        _safe_scrape(CatererScraper(intake)),
        _safe_scrape(FloristScraper(intake)),
        _safe_scrape(PhotographerScraper(intake)),
        _safe_scrape(DJScraper(intake)),
        _safe_scrape(VideographerScraper(intake)),
        _safe_scrape(BakerScraper(intake)),
        _safe_scrape(HairMakeupScraper(intake)),
        _safe_scrape(TransportationScraper(intake)),
    )

    logger.info(
        "Scrape complete — ceremony: %d, reception: %d, caterers: %d, "
        "florists: %d, photographers: %d, djs: %d, videographers: %d, "
        "bakers: %d, hair/makeup: %d, transport: %d",
        len(venue_results.ceremony), len(venue_results.reception),
        len(caterers), len(florists), len(photographers),
        len(djs), len(videographers), len(bakers), len(hair_makeup), len(transportation),
    )

    cross_sell_raw = {
        "dj": djs,
        "videographer": videographers,
        "baker": bakers,
        "hair_makeup": hair_makeup,
        "transportation": transportation,
    }

    # 3. Rank and summarize
    results = await rank_and_summarize(
        intake=intake,
        venue_results=venue_results,
        caterers=caterers,
        florists=florists,
        photographers=photographers,
        cross_sell_raw=cross_sell_raw,
        advisory_constraints=constraint_result.advisory_summary(),
    )

    logger.info("Pipeline complete.")
    return results


async def _safe_scrape(scraper) -> list:
    try:
        return await scraper.scrape()
    except Exception as exc:
        logger.warning("Scraper %s failed: %s", type(scraper).__name__, exc, exc_info=True)
        return []
