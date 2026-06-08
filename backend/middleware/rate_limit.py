"""
middleware/rate_limit.py

Per-IP rate limiting via slowapi.

Limits are intentionally tight on /api/intake because each call triggers
Playwright scrapers and an Anthropic API call — both cost real money.
Looser limits on cheaper endpoints like /api/results and /api/health.

Limits (per IP):
  /api/intake          →  5 / hour   (expensive: scrapers + LLM)
  /api/payments/*      →  20 / hour  (moderate: Stripe calls)
  /api/results/*       →  120 / hour (cheap: in-memory dict lookup)
  global fallback      →  200 / hour
"""

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["200/hour"],
    headers_enabled=True,  # Sends X-RateLimit-* headers so clients can self-throttle
)

# Named limits imported by route handlers
INTAKE_LIMIT    = "5/hour"
PAYMENTS_LIMIT  = "20/hour"
RESULTS_LIMIT   = "120/hour"
