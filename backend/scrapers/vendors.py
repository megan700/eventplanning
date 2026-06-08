from models.vendor import VendorCategory
from scrapers.base import BaseScraper
from models.intake import WeddingIntake


class VenueScraper(BaseScraper):
    category = VendorCategory.VENUE

    def __init__(self, intake: WeddingIntake) -> None:
        super().__init__(intake)

    @property
    def _search_query(self) -> str:
        style_hint = f"{self.intake.style} " if self.intake.style != "other" else ""
        return f"{style_hint}wedding venues in {self.intake.location}"


class CatererScraper(BaseScraper):
    category = VendorCategory.CATERER

    def __init__(self, intake: WeddingIntake) -> None:
        super().__init__(intake)

    @property
    def _search_query(self) -> str:
        return f"wedding catering services in {self.intake.location}"


class FloristScraper(BaseScraper):
    category = VendorCategory.FLORIST

    def __init__(self, intake: WeddingIntake) -> None:
        super().__init__(intake)

    @property
    def _search_query(self) -> str:
        return f"wedding florists in {self.intake.location}"


class PhotographerScraper(BaseScraper):
    category = VendorCategory.PHOTOGRAPHER

    def __init__(self, intake: WeddingIntake) -> None:
        super().__init__(intake)

    @property
    def _search_query(self) -> str:
        return f"wedding photographers in {self.intake.location}"


class DJScraper(BaseScraper):
    category = VendorCategory.DJ

    def __init__(self, intake: WeddingIntake) -> None:
        super().__init__(intake)

    @property
    def _search_query(self) -> str:
        return f"wedding DJ services in {self.intake.location}"


class VideographerScraper(BaseScraper):
    category = VendorCategory.VIDEOGRAPHER

    def __init__(self, intake: WeddingIntake) -> None:
        super().__init__(intake)

    @property
    def _search_query(self) -> str:
        return f"wedding videographers in {self.intake.location}"


class BakerScraper(BaseScraper):
    category = VendorCategory.BAKER

    def __init__(self, intake: WeddingIntake) -> None:
        super().__init__(intake)

    @property
    def _search_query(self) -> str:
        dietary = " ".join(self.intake.dietary_restrictions or [])
        hint = f"{dietary} " if dietary and dietary != "none" else ""
        return f"{hint}wedding cake bakery in {self.intake.location}"


class HairMakeupScraper(BaseScraper):
    category = VendorCategory.HAIR_MAKEUP

    def __init__(self, intake: WeddingIntake) -> None:
        super().__init__(intake)

    @property
    def _search_query(self) -> str:
        return f"wedding hair makeup artists in {self.intake.location}"


class TransportationScraper(BaseScraper):
    category = VendorCategory.TRANSPORTATION

    def __init__(self, intake: WeddingIntake) -> None:
        super().__init__(intake)

    @property
    def _search_query(self) -> str:
        return f"wedding transportation limo service in {self.intake.location}"
