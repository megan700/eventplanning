"""
constraints.py — Feasibility and compatibility checker.

Called by the orchestrator immediately after intake is received, before
any scraping begins. Returns a list of Constraint objects. Hard constraints
abort the pipeline and surface a clear message to the user. Advisory
constraints are passed through to the summarizer so it can apply them
when filtering and ranking vendor results.

Design principle: be direct, not apologetic. The messages here are written
to inform, not to hedge. "X won't work because Y" is more useful than
"You might want to consider that X could potentially..."
"""

from dataclasses import dataclass, field
from enum import Enum
import re

from models.intake import WeddingIntake


class Severity(str, Enum):
    # Pipeline continues; constraint is forwarded to the summarizer as a filter rule.
    ADVISORY = "advisory"
    # Pipeline is halted. The API returns a 422 with the constraint message.
    HARD = "hard"


@dataclass
class Constraint:
    severity: Severity
    code: str           # Machine-readable identifier for tests and logging
    message: str        # Human-readable message surfaced to the user
    suggestion: str     # Concrete alternative to offer


@dataclass
class ConstraintResult:
    constraints: list[Constraint] = field(default_factory=list)

    @property
    def hard_blocks(self) -> list[Constraint]:
        return [c for c in self.constraints if c.severity == Severity.HARD]

    @property
    def advisories(self) -> list[Constraint]:
        return [c for c in self.constraints if c.severity == Severity.ADVISORY]

    @property
    def is_blocked(self) -> bool:
        return len(self.hard_blocks) > 0

    def advisory_summary(self) -> str:
        """Formatted string passed to the summarizer prompt."""
        if not self.advisories:
            return ""
        lines = ["The following constraints must be respected when selecting vendors:"]
        for c in self.advisories:
            lines.append(f"- [{c.code}] {c.message} Suggestion: {c.suggestion}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Religious / dietary compatibility tables
# ---------------------------------------------------------------------------

# Maps a religious background to dietary standards that are implied by it.
# These are additive — a Muslim wedding implies halal, which implies no pork,
# no alcohol. We check all implied restrictions.
RELIGION_IMPLIES: dict[str, list[str]] = {
    "muslim": ["halal", "no_pork", "no_alcohol"],
    "islam": ["halal", "no_pork", "no_alcohol"],
    "jewish": ["kosher", "no_pork"],
    "judaism": ["kosher", "no_pork"],
    "hindu": ["no_beef"],
    "seventh-day adventist": ["vegetarian", "no_alcohol"],
    "buddhist": ["vegetarian"],
    "jain": ["vegan", "no_root_vegetables"],
}

# Venues that are not available for non-member / general public civil weddings.
# This is a non-exhaustive list of the most commonly requested impossible venues.
RESTRICTED_VENUES: dict[str, dict] = {
    "st. peter's basilica": {
        "reason": "St. Peter's Basilica in Vatican City does not host weddings for the general public. It is reserved for Catholic weddings of Vatican employees and their families.",
        "suggestion": "Consider a Roman Catholic ceremony at one of Rome's stunning public basilicas — Sant'Agnese in Agone, Santa Maria Maggiore, or the Basilica di Santa Maria in Trastevere all permit Catholic weddings with proper preparation.",
    },
    "st peter's basilica": {
        "reason": "St. Peter's Basilica in Vatican City does not host weddings for the general public. It is reserved for Catholic weddings of Vatican employees and their families.",
        "suggestion": "Consider a Roman Catholic ceremony at one of Rome's stunning public basilicas — Sant'Agnese in Agone, Santa Maria Maggiore, or the Basilica di Santa Maria in Trastevere all permit Catholic weddings with proper preparation.",
    },
    "the white house": {
        "reason": "The White House does not host private events or weddings.",
        "suggestion": "Washington D.C. has exceptional venue options — the National Portrait Gallery courtyard and Dumbarton Oaks are both architecturally striking and available for private events.",
    },
    "buckingham palace": {
        "reason": "Buckingham Palace is not available as a wedding venue.",
        "suggestion": "London has several royal-adjacent venues available for private hire, including Kensington Palace's Orangery and the Banqueting House in Whitehall.",
    },
    "the eiffel tower": {
        "reason": "The Eiffel Tower itself cannot be rented for a wedding ceremony.",
        "suggestion": "The Eiffel Tower's first floor restaurant, 58 Tour Eiffel, does host private dining events with full tower views. The Champ de Mars gardens nearby are a popular ceremony backdrop.",
    },
    "sistine chapel": {
        "reason": "The Sistine Chapel is a papal chapel and is not available for weddings.",
        "suggestion": "For a ceremony in Vatican City's sphere, the Church of Santo Stefano degli Abissini near St. Peter's has hosted private ceremonies. Rome's smaller titular churches are another excellent option.",
    },
    "notre dame": {
        "reason": "Notre-Dame Cathedral in Paris is closed for restoration following the 2019 fire and has no confirmed reopening date for events.",
        "suggestion": "Sainte-Chapelle on Île de la Cité is an extraordinary Gothic chapel available for civil ceremonies. La Madeleine and Saint-Sulpice are open for Catholic weddings.",
    },
}

# Budget thresholds (USD) per guest, below which a catering style is implausible.
# These are conservative floor estimates — a signal to raise, not a hard stop.
CATERING_MIN_PER_GUEST: dict[str, int] = {
    "plated": 120,
    "buffet": 75,
    "cocktail": 60,
    "food_trucks": 40,
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def check_intake(intake: WeddingIntake) -> ConstraintResult:
    """
    Run all constraint checks against a validated WeddingIntake.
    Returns a ConstraintResult — check .is_blocked before proceeding.
    """
    result = ConstraintResult()

    _check_restricted_venue(intake, result)
    _check_dietary_religion_conflicts(intake, result)
    _check_budget_feasibility(intake, result)
    _check_notes_for_flags(intake, result)

    return result


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------

def _check_restricted_venue(intake: WeddingIntake, result: ConstraintResult) -> None:
    """Flag venue requests in extra_notes that are known to be unavailable."""
    if not intake.extra_notes:  # type: ignore
        return

    notes_lower = intake.extra_notes.lower()
    for venue_key, info in RESTRICTED_VENUES.items():
        if venue_key in notes_lower:
            result.constraints.append(Constraint(
                severity=Severity.HARD,
                code="VENUE_NOT_AVAILABLE",
                message=info["reason"],
                suggestion=info["suggestion"],
            ))


def _check_dietary_religion_conflicts(
    intake: WeddingIntake, result: ConstraintResult
) -> None:
    """
    Build the full set of effective dietary restrictions from both the explicit
    dietary_restrictions field and the implied restrictions of religious_background.
    Then check for internal conflicts and pass the unified set as advisories.
    """
    effective: set[str] = set(r.lower() for r in intake.dietary_restrictions)

    if intake.religious_background:
        religion_key = intake.religious_background.lower().strip()
        implied = RELIGION_IMPLIES.get(religion_key, [])
        effective.update(implied)

    # Write the unified set back as a single advisory so the summarizer has it.
    if effective:
        restrictions_str = ", ".join(sorted(effective))
        result.constraints.append(Constraint(
            severity=Severity.ADVISORY,
            code="DIETARY_REQUIREMENTS",
            message=f"This wedding requires catering that is: {restrictions_str}.",
            suggestion=(
                "Only recommend caterers who explicitly accommodate these requirements. "
                "Do not suggest menus, appetizers, or catering styles that conflict with "
                f"any of the following: {restrictions_str}."
            ),
        ))

    # Detect explicit self-contradictions.
    if "halal" in effective and "kosher" in effective:
        result.constraints.append(Constraint(
            severity=Severity.ADVISORY,
            code="HALAL_KOSHER_CONFLICT",
            message=(
                "Both halal and kosher requirements are listed. These are related but "
                "distinct certifications — a caterer must hold both independently. "
                "This significantly narrows your options."
            ),
            suggestion=(
                "Search specifically for caterers with dual halal/kosher certification, "
                "or consider a caterer who serves only mutually permissible foods "
                "(no pork, no shellfish, no alcohol, hand-slaughtered meat)."
            ),
        ))

    if "vegan" in effective and "kosher" in effective:
        result.constraints.append(Constraint(
            severity=Severity.ADVISORY,
            code="VEGAN_KOSHER_NOTE",
            message="A vegan kosher menu is very achievable — all plant-based food is inherently pareve.",
            suggestion="Focus on caterers with kosher certification; a fully plant-based menu removes any meat/dairy separation concerns.",
        ))


def _check_budget_feasibility(intake: WeddingIntake, result: ConstraintResult) -> None:
    """
    Warn when the per-guest catering budget is below the realistic floor for
    the chosen catering style. Not a hard block — couples may have a venue
    that includes catering, or may be adjusting their plan.
    """
    if intake.catering_preference == "flexible":
        return

    # Rough heuristic: catering typically consumes 35–45% of a wedding budget.
    catering_budget = intake.budget_usd * 0.40
    per_guest = catering_budget / intake.guest_count if intake.guest_count else 0
    floor = CATERING_MIN_PER_GUEST.get(intake.catering_preference, 0)

    if floor and per_guest < floor:
        result.constraints.append(Constraint(
            severity=Severity.ADVISORY,
            code="BUDGET_CATERING_TENSION",
            message=(
                f"At {intake.guest_count} guests on a ${intake.budget_usd:,} budget, "
                f"the estimated catering allocation is ${per_guest:.0f}/guest. "
                f"A {intake.catering_preference} service typically starts around ${floor}/guest."
            ),
            suggestion=(
                f"Consider a buffet or cocktail-style reception to stay within budget, "
                f"or prioritize caterers who offer flexible per-head pricing. "
                f"Alternatively, reducing the guest list or increasing the budget "
                f"would make {intake.catering_preference} service more feasible."
            ),
        ))


def _check_notes_for_flags(intake: WeddingIntake, result: ConstraintResult) -> None:
    """
    Light parse of extra_notes for signals that should generate advisories
    even when structured fields weren't filled in — a belt-and-suspenders check.
    """
    if not intake.extra_notes:  # type: ignore
        return

    notes_lower = intake.extra_notes.lower()

    # Alcohol signals
    alcohol_free_patterns = [r"\bno alcohol\b", r"\bdry wedding\b", r"\balcohol[- ]free\b", r"\bno bar\b"]
    if any(re.search(p, notes_lower) for p in alcohol_free_patterns):
        if "no_alcohol" not in [c.code for c in result.constraints]:
            result.constraints.append(Constraint(
                severity=Severity.ADVISORY,
                code="NO_ALCOHOL_REQUESTED",
                message="The couple has requested a dry reception with no alcohol served.",
                suggestion="Only recommend caterers and venues that support alcohol-free events.",
            ))

    # Outdoor + weather risk note
    if intake.indoor_outdoor == "outdoor":
        if re.search(r"\b(winter|january|february|december|november)\b", notes_lower):
            result.constraints.append(Constraint(
                severity=Severity.ADVISORY,
                code="OUTDOOR_WINTER_RISK",
                message="An outdoor venue in winter months carries meaningful weather risk.",
                suggestion=(
                    "Prioritize outdoor venues that offer a heated tent or indoor backup option. "
                    "Flag this risk clearly in the results summary."
                ),
            ))
