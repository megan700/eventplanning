"""
api/outreach.py

POST /api/outreach/draft

Given a vendor's details and the couple's planning context, asks Claude to
draft a professional, personalized vendor inquiry email — subject line and body.

Uses Haiku for speed (this is a quick generation, not deep reasoning).
Rate limited per IP.
"""

import asyncio
import logging
import os
from typing import Optional

import anthropic
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from middleware.rate_limit import limiter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/outreach", tags=["outreach"])

_MODEL = "claude-haiku-4-5-20251001"


class DraftRequest(BaseModel):
    vendor_name: str
    vendor_type: str                   # "Photographer", "Caterer", etc.
    vendor_address: Optional[str] = None
    intake_summary: Optional[str] = None   # The AI summary from planning results
    couple_label: Optional[str] = "the couple"   # "bride & groom", "two brides", etc.
    wedding_date: Optional[str] = None
    guest_count: Optional[int] = None
    location: Optional[str] = None


class DraftResponse(BaseModel):
    subject: str
    body: str


_CATEGORY_QUESTIONS = {
    "photographer": [
        "your availability on our date",
        "your package options and what's included",
        "how many hours of coverage you typically provide",
        "whether you have a second shooter",
        "your editing timeline and how photos are delivered",
    ],
    "caterer": [
        "your availability and minimums for our guest count",
        "whether you offer tastings",
        "how you handle dietary restrictions and allergies",
        "what's included in your service (staff, rentals, setup/teardown)",
        "your pricing structure",
    ],
    "venue": [
        "your availability on our date",
        "your capacity and indoor/outdoor options",
        "what's included in the rental (catering kitchen, tables, chairs, AV)",
        "your vendor restrictions or preferred vendor list",
        "your pricing and deposit requirements",
    ],
    "florist": [
        "your availability on our date",
        "your minimum order requirements",
        "whether you're familiar with our venue",
        "your process for consultations and mock-ups",
        "your pricing structure for bridal party and ceremony/reception arrangements",
    ],
    "dj": [
        "your availability on our date",
        "your experience with weddings at our venue",
        "what equipment you provide",
        "how you handle song requests and do-not-play lists",
        "your pricing and what's included",
    ],
    "videographer": [
        "your availability on our date",
        "your package options and typical deliverables",
        "your editing style and turnaround time",
        "whether you work alongside photographers",
        "your pricing structure",
    ],
    "baker": [
        "your availability on our date",
        "whether you offer tastings",
        "how far in advance you need the final design confirmed",
        "your delivery and setup process",
        "your pricing per serving and minimum order",
    ],
}

_DEFAULT_QUESTIONS = [
    "your availability on our date",
    "your pricing and package options",
    "your experience with weddings similar to ours",
    "your booking process and deposit requirements",
]


def _get_questions(vendor_type: str) -> list[str]:
    key = vendor_type.lower().strip()
    for k, v in _CATEGORY_QUESTIONS.items():
        if k in key:
            return v
    return _DEFAULT_QUESTIONS


_SYSTEM = (
    "You are a professional wedding planner drafting a vendor inquiry email on behalf of a couple. "
    "Write in a warm but professional tone. Be specific and concise — vendors are busy. "
    "Do not use filler phrases like 'I hope this email finds you well'. "
    "Respond ONLY with valid JSON: {\"subject\": \"...\", \"body\": \"...\"}. "
    "The body should use plain text with line breaks, no markdown."
)


async def _draft_email(req: DraftRequest) -> DraftResponse:
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    questions = _get_questions(req.vendor_type)
    questions_str = "\n".join(f"- {q}" for q in questions)

    context_parts = []
    if req.wedding_date:
        context_parts.append(f"Wedding date: {req.wedding_date}")
    if req.guest_count:
        context_parts.append(f"Guest count: approximately {req.guest_count}")
    if req.location:
        context_parts.append(f"Location: {req.location}")
    if req.intake_summary:
        context_parts.append(f"Wedding vision: {req.intake_summary}")
    context_str = "\n".join(context_parts) if context_parts else "Details to be provided on request."

    prompt = f"""Draft a vendor inquiry email for {req.couple_label} reaching out to a {req.vendor_type}.

Vendor: {req.vendor_name}{f', {req.vendor_address}' if req.vendor_address else ''}

Wedding details:
{context_str}

The email should ask about:
{questions_str}

Keep the body under 200 words. Sign off from "us" (the couple), not by name.
Return JSON only: {{"subject": "...", "body": "..."}}"""

    message = await asyncio.to_thread(
        client.messages.create,
        model=_MODEL,
        max_tokens=600,
        system=_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    )

    import json
    text = message.content[0].text.strip()
    # Strip markdown fences if model adds them
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    data = json.loads(text.strip())
    return DraftResponse(subject=data["subject"], body=data["body"])


@router.post("/draft", response_model=DraftResponse)
@limiter.limit("30/hour")
async def draft_vendor_email(request: Request, body: DraftRequest):
    """
    Draft a personalized vendor inquiry email using Claude.
    Fast (Haiku), no file storage, no PII retained.
    """
    if not body.vendor_name or not body.vendor_type:
        raise HTTPException(status_code=400, detail="vendor_name and vendor_type are required.")
    try:
        return await _draft_email(body)
    except Exception as exc:
        logger.error("Email draft failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Could not generate email. Please try again.")
