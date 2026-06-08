"""
api/contracts.py

POST /api/contracts/analyze

Accepts a wedding vendor contract PDF (multipart upload), uploads it to the
Anthropic Files API, then analyzes it with Claude Opus 4.7 + adaptive thinking
to surface red flags, hidden fees, liability gaps, and missing protections.

The Files API file is always deleted after analysis — no PII retained.

Security:
  - MIME type validated before upload (must be application/pdf)
  - File size capped at 10 MB
  - File deleted from Anthropic storage immediately after analysis
  - Rate limited (5 / hour per IP — Files API + Opus is expensive)
"""

import asyncio
import json
import logging
import os
from typing import Optional

import anthropic
from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from middleware.rate_limit import limiter
from models.contracts import ContractAnalysis, ContractFinding

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/contracts", tags=["contracts"])

_MODEL = "claude-opus-4-7"
_MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB
_FILES_BETA = "files-api-2025-04-14"

_SYSTEM_PROMPT = """\
You are an expert wedding contract attorney with 20 years of experience reviewing
vendor agreements. You protect couples by identifying clauses that could cost them
money, limit recourse, or leave them exposed on their wedding day.

You MUST respond with valid JSON only — no markdown, no preamble.
"""

_USER_PROMPT = """\
Review this wedding vendor contract carefully. Identify every clause that is
concerning, unusual, one-sided, or legally risky. Also note missing protections
that reputable vendors typically include.

Respond ONLY with this JSON structure (no markdown fences):
{
  "vendor_name": "Name if found in contract, else null",
  "vendor_type": "E.g. Photographer, Caterer, Venue, Florist, etc.",
  "summary": "2–3 sentence plain-language overview of this contract's overall risk level and what the couple should know.",
  "score": <integer 0-100, where 100 = perfectly fair contract, 0 = extremely risky>,
  "findings": [
    {
      "severity": "high|medium|low",
      "category": "one of: cancellation_policy | payment_schedule | hidden_fees | liability | force_majeure | substitution_clause | exclusivity | intellectual_property | damage_deposit | overtime_fees | vendor_bankruptcy | dispute_resolution | photo_video_rights | alcohol_liability | noise_curfew | other",
      "quote": "The exact clause text from the contract (keep under 200 chars if possible)",
      "explanation": "Plain-language explanation of why this clause is concerning and what it means for the couple."
    }
  ],
  "missing_protections": [
    "Describe a clause that should be in this contract but is absent"
  ],
  "positives": [
    "Any genuinely couple-friendly clauses or strong protections found"
  ]
}

Severity guide:
  high   — could result in loss of deposit, no recourse, or serious liability
  medium — unfavorable but manageable; worth negotiating
  low    — minor asymmetry or unusual phrasing worth noting

Focus on:
1. Cancellation / force majeure terms (who keeps the deposit and under what conditions)
2. Hidden fees (overtime, travel, setup, gratuity, service charges not in headline price)
3. Substitution clauses (can the vendor send someone else on the day?)
4. Liability caps and indemnification language
5. Payment schedule and final payment timing
6. What happens if the vendor goes out of business
7. Photo/video rights and exclusivity
8. Dispute resolution (binding arbitration waivers, jurisdiction clauses)
9. What's NOT in the contract that should be

Be thorough. A finding for every real concern is better than a short list.
"""


def _validate_pdf(file: UploadFile, content: bytes) -> None:
    """Raise HTTPException if the file is not a valid PDF within size limits."""
    if len(content) > _MAX_FILE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size is {_MAX_FILE_BYTES // (1024*1024)} MB.",
        )

    content_type = (file.content_type or "").lower()
    is_pdf_mime = content_type in ("application/pdf", "application/x-pdf")
    is_pdf_magic = content[:4] == b"%PDF"

    if not (is_pdf_mime or is_pdf_magic):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are accepted. Please upload your contract as a PDF.",
        )


async def _analyze_contract(pdf_bytes: bytes, filename: str) -> ContractAnalysis:
    """Upload PDF to Files API, analyze with Opus 4.7, delete file, return findings."""
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    file_id: Optional[str] = None

    try:
        # Upload to Files API
        uploaded = await asyncio.to_thread(
            client.beta.files.upload,
            file=(filename, pdf_bytes, "application/pdf"),
        )
        file_id = uploaded.id
        logger.info("Uploaded contract to Files API: %s", file_id)

        # Analyze with Opus 4.7 + adaptive thinking
        response = await asyncio.to_thread(
            client.beta.messages.create,
            model=_MODEL,
            max_tokens=4096,
            thinking={"type": "adaptive"},
            system=_SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "document",
                            "source": {"type": "file", "file_id": file_id},
                        },
                        {"type": "text", "text": _USER_PROMPT},
                    ],
                }
            ],
            betas=[_FILES_BETA],
        )

        # Extract text from response (skip thinking blocks)
        text_content = next(
            (block.text for block in response.content if block.type == "text"),
            None,
        )
        if not text_content:
            raise ValueError("No text content in response")

        data = json.loads(text_content)

        findings = [
            ContractFinding(
                severity=f["severity"],
                category=f["category"],
                quote=f.get("quote", ""),
                explanation=f["explanation"],
            )
            for f in data.get("findings", [])
        ]

        return ContractAnalysis(
            vendor_name=data.get("vendor_name"),
            vendor_type=data.get("vendor_type"),
            summary=data.get("summary", ""),
            score=int(data.get("score", 50)),
            findings=findings,
            missing_protections=data.get("missing_protections", []),
            positives=data.get("positives", []),
        )

    except json.JSONDecodeError as exc:
        logger.error("Contract analysis returned invalid JSON: %s", exc)
        raise HTTPException(
            status_code=500,
            detail="Analysis failed — response was not valid JSON. Please try again.",
        )
    except Exception as exc:
        logger.error("Contract analysis error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Contract analysis failed. Please try again.")
    finally:
        # Always clean up — no contract data left in Anthropic storage
        if file_id:
            try:
                await asyncio.to_thread(client.beta.files.delete, file_id)
                logger.info("Deleted contract file from Files API: %s", file_id)
            except Exception as exc:
                logger.warning("Could not delete Files API file %s: %s", file_id, exc)


@router.post("/analyze", response_model=ContractAnalysis)
@limiter.limit("5/hour")
async def analyze_contract(
    request: Request,
    file: UploadFile = File(..., description="Vendor contract PDF (max 10 MB)"),
):
    """
    Upload a vendor contract PDF and receive a structured risk analysis.
    The file is deleted from Anthropic's storage immediately after analysis.
    """
    pdf_bytes = await file.read()
    _validate_pdf(file, pdf_bytes)

    safe_filename = os.path.basename(file.filename or "contract.pdf")
    analysis = await _analyze_contract(pdf_bytes, safe_filename)
    return analysis
