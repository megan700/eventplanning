"""
middleware/sanitize.py

Sanitizes free-text intake fields before they reach the LLM.

Two threat classes addressed:
  1. XSS / HTML injection — strip all tags from user-supplied strings.
  2. Prompt injection — detect and neutralize attempts to override the
     system prompt via extra_notes or other free-text fields.

This runs as a pure function called from the API layer, not as a
FastAPI middleware, so it can raise HTTPException with a clear message.
"""

import re
import bleach
from fastapi import HTTPException

from models.intake import WeddingIntake


# Phrases that are characteristic of prompt injection attempts.
# Not exhaustive — this is a first-pass heuristic layer, not a silver bullet.
_INJECTION_PATTERNS = [
    r"ignore (previous|all|the above|prior) instructions",
    r"disregard (previous|all|the above|prior)",
    r"you are now",
    r"new (instructions|directive|system prompt)",
    r"forget (everything|your instructions|what you were told)",
    r"act as (a|an|if)",
    r"jailbreak",
    r"do anything now",
    r"dan mode",
    r"developer mode",
    r"\[system\]",
    r"<\|im_start\|>",
    r"<\|im_end\|>",
]

_INJECTION_RE = re.compile(
    "|".join(_INJECTION_PATTERNS),
    re.IGNORECASE,
)

# Maximum character length for free-text fields.
# Keeps context window costs bounded and limits injection surface area.
_MAX_FREE_TEXT_LEN = 1000


def sanitize_intake(intake: WeddingIntake) -> WeddingIntake:
    """
    Return a sanitized copy of the intake with all free-text fields cleaned.
    Raises HTTPException 400 if a prompt injection attempt is detected.
    """
    fields_to_sanitize = ["extra_notes", "religious_background"]

    data = intake.model_dump()

    for field in fields_to_sanitize:
        value = data.get(field)
        if not value:
            continue

        # 1. Strip HTML tags
        cleaned = bleach.clean(value, tags=[], strip=True)

        # 2. Enforce length cap
        cleaned = cleaned[:_MAX_FREE_TEXT_LEN]

        # 3. Check for prompt injection
        if _INJECTION_RE.search(cleaned):
            raise HTTPException(
                status_code=400,
                detail=(
                    "One of your text fields contains content that can't be processed. "
                    "Please rephrase your request."
                ),
            )

        data[field] = cleaned

    return WeddingIntake(**data)
