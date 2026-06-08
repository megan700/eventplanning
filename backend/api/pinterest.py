"""
api/pinterest.py

POST /api/pinterest/analyze

Scrapes a public Pinterest board with Playwright, downloads a sample of pin
images, and sends them to Claude Vision (Haiku) to extract wedding style
signals (palette, keywords, aesthetic summary).

Security:
  - URL validated against pinterest.com domain before any network call
  - Query params and fragments stripped (SSRF / redirect mitigation)
  - Image download size capped at 1 MB per image
  - Rate limited aggressively — Playwright + Vision is expensive
  - Only HTTPS URLs accepted
"""

import asyncio
import base64
import logging
import json
import os
import re
from typing import Optional
from urllib.parse import urlparse

import anthropic
import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from middleware.rate_limit import limiter
from models.pinterest import StyleSignals

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/pinterest", tags=["pinterest"])

_VISION_MODEL = "claude-haiku-4-5-20251001"
_MAX_IMAGES = 9
_IMAGE_SIZE_LIMIT = 1 * 1024 * 1024  # 1 MB


class PinterestRequest(BaseModel):
    url: str


def _validate_pinterest_url(raw_url: str) -> str:
    """
    Returns a sanitized URL if valid; raises HTTPException otherwise.
    Accepts only https pinterest.com (and regional variants) board paths.
    """
    url = raw_url.strip()
    try:
        parsed = urlparse(url)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid URL.")

    if parsed.scheme not in ("https", "http"):
        raise HTTPException(status_code=400, detail="URL must use HTTPS.")

    hostname = (parsed.hostname or "").lower()
    is_pinterest = (
        hostname == "pinterest.com"
        or hostname.endswith(".pinterest.com")
        or bool(re.match(r"^pinterest\.[a-z]{2,6}$", hostname))
    )
    if not is_pinterest:
        raise HTTPException(
            status_code=400,
            detail="URL must be a Pinterest board URL (e.g. pinterest.com/username/boardname/).",
        )

    path_parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(path_parts) < 2:
        raise HTTPException(
            status_code=400,
            detail="URL must point to a board, not just a profile (e.g. pinterest.com/user/board/).",
        )

    # Rebuild URL without query params or fragment — prevents open-redirect and SSRF
    return f"https://{hostname}/{'/'.join(path_parts)}/"


async def _scrape_image_urls(board_url: str) -> list[str]:
    """Load the board in Playwright and extract pin image URLs."""
    from playwright.async_api import async_playwright

    image_urls: list[str] = []

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        try:
            context = await browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/121.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1280, "height": 900},
            )
            page = await context.new_page()

            # Block analytics/ads to speed up page load
            await page.route(
                re.compile(r"(ads|analytics|tracking|pixel|log\.pinterest)"),
                lambda route: route.abort(),
            )

            await page.goto(board_url, wait_until="domcontentloaded", timeout=25000)

            try:
                await page.wait_for_selector("img[src*='pinimg.com']", timeout=10000)
            except Exception:
                pass  # Extract what loaded even on timeout

            # Scroll to trigger lazy-load
            await page.evaluate("window.scrollBy(0, 1400)")
            await asyncio.sleep(1.5)

            urls: list[str] = await page.evaluate("""
                () => {
                    const imgs = document.querySelectorAll('img[src*="pinimg.com"]');
                    const seen = new Set();
                    const out = [];
                    for (const img of imgs) {
                        const src = img.src || img.currentSrc || '';
                        if (
                            src &&
                            (src.includes('736x') || src.includes('564x') || src.includes('originals')) &&
                            !seen.has(src)
                        ) {
                            seen.add(src);
                            out.push(src);
                        }
                    }
                    return out;
                }
            """)
            image_urls = urls or []

        finally:
            await browser.close()

    return image_urls[:_MAX_IMAGES]


async def _download_image(
    client: httpx.AsyncClient, url: str
) -> Optional[tuple[str, str]]:
    """
    Download one image and return (base64_data, media_type) or None on failure.
    Validates content-type and enforces size cap before decoding.
    """
    try:
        resp = await client.get(url, timeout=8.0, follow_redirects=True)
        resp.raise_for_status()

        content_type = resp.headers.get("content-type", "image/jpeg")
        media_type = content_type.split(";")[0].strip()
        if media_type not in ("image/jpeg", "image/png", "image/webp", "image/gif"):
            media_type = "image/jpeg"

        if len(resp.content) > _IMAGE_SIZE_LIMIT:
            logger.debug("Skipping oversized image: %s (%d bytes)", url, len(resp.content))
            return None

        b64 = base64.standard_b64encode(resp.content).decode("utf-8")
        return b64, media_type

    except Exception as exc:
        logger.debug("Failed to download pin image %s: %s", url, exc)
        return None


async def _analyze_with_vision(images: list[tuple[str, str]]) -> StyleSignals:
    """Send images to Claude Vision (Haiku) and extract style signals."""
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    content: list[dict] = []
    for b64_data, media_type in images:
        content.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": media_type,
                "data": b64_data,
            },
        })

    content.append({
        "type": "text",
        "text": (
            "These images are from a couple's Pinterest wedding inspiration board. "
            "Analyze the visual aesthetic. Respond ONLY with valid JSON, no markdown:\n"
            "{\n"
            '  "palette": ["#hex1","#hex2","#hex3","#hex4","#hex5"],\n'
            '  "keywords": ["word1","word2","word3","word4","word5","word6"],\n'
            '  "aesthetic_summary": "2–3 sentences describing the wedding aesthetic.",\n'
            '  "mood": "2–4 word evocative mood label"\n'
            "}\n\n"
            "palette — 5 most dominant/recurring colors as hex codes.\n"
            "keywords — style descriptors: textures, vibes, settings, eras "
            "(e.g. 'romantic', 'rustic', 'blush', 'outdoor', 'vintage', 'candlelit').\n"
            "aesthetic_summary — what kind of wedding this couple envisions.\n"
            "mood — a short label like 'romantic garden party' or 'modern minimalist'."
        ),
    })

    message = await asyncio.to_thread(
        client.messages.create,
        model=_VISION_MODEL,
        max_tokens=600,
        messages=[{"role": "user", "content": content}],
    )

    data = json.loads(message.content[0].text)
    return StyleSignals(
        palette=data.get("palette", []),
        keywords=data.get("keywords", []),
        aesthetic_summary=data.get("aesthetic_summary", ""),
        mood=data.get("mood", ""),
    )


@router.post("/analyze", response_model=StyleSignals)
@limiter.limit("10/hour")
async def analyze_pinterest_board(
    request: Request,
    body: PinterestRequest,
):
    """
    Scrape a public Pinterest board and analyze its aesthetic using Claude Vision.
    Returns style signals that inform vendor ranking and the planning results summary.
    """
    board_url = _validate_pinterest_url(body.url)

    try:
        image_urls = await _scrape_image_urls(board_url)
    except Exception as exc:
        logger.warning("Pinterest scrape failed for %s: %s", board_url, exc)
        raise HTTPException(
            status_code=422,
            detail="Could not load the Pinterest board. Make sure it's public and try again.",
        )

    if not image_urls:
        raise HTTPException(
            status_code=422,
            detail=(
                "No images found on this board. "
                "Make sure the board is public and has at least a few pins."
            ),
        )

    async with httpx.AsyncClient() as http_client:
        results = await asyncio.gather(
            *[_download_image(http_client, url) for url in image_urls]
        )

    images = [r for r in results if r is not None]
    if not images:
        raise HTTPException(
            status_code=422,
            detail="Could not download images from this board. Please try again.",
        )

    try:
        signals = await _analyze_with_vision(images)
    except json.JSONDecodeError as exc:
        logger.error("Vision response was not valid JSON: %s", exc)
        raise HTTPException(status_code=500, detail="Style analysis failed. Please try again.")
    except Exception as exc:
        logger.error("Vision analysis error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Style analysis failed. Please try again.")

    signals.source_url = board_url
    return signals
