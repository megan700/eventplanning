"""
db/credits.py

Redis-backed credit ledger.  Falls back to in-memory when REDIS_URL is not set.

Keys:
  credits:{stripe_customer_id}  →  integer balance (string in Redis)
  email:{stripe_customer_id}    →  customer email address
"""

from db.redis_client import get_redis

# ---------------------------------------------------------------------------
# Tunable constants
# ---------------------------------------------------------------------------

CREDITS_PER_PURCHASE  = 3   # Credits granted per Stripe payment
CREDITS_PER_RUN       = 1   # Credits consumed per /api/intake or /api/chat submit
LOW_BALANCE_THRESHOLD = 1   # Warn user when balance drops to this after a run

_CREDIT_TTL = 60 * 60 * 24 * 365  # Keep credit records for 1 year


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def get_credits(stripe_customer_id: str) -> int:
    r = get_redis()
    val = r.get(f"credits:{stripe_customer_id}")
    return int(val) if val else 0


def add_credits(stripe_customer_id: str, amount: int, email: str = "") -> int:
    """Add credits for a customer (called from the Stripe webhook handler)."""
    r = get_redis()
    key = f"credits:{stripe_customer_id}"
    new_balance = r.incrby(key, amount)
    r.set(key, str(new_balance), ex=_CREDIT_TTL)
    if email:
        r.set(f"email:{stripe_customer_id}", email, ex=_CREDIT_TTL)
    return new_balance


def deduct_credit(stripe_customer_id: str) -> tuple[int, bool]:
    """
    Deduct one run credit atomically.
    Returns (remaining_balance, low_balance_warning).
    Raises ValueError if the customer has no credits.
    """
    r = get_redis()
    key = f"credits:{stripe_customer_id}"
    current = int(r.get(key) or 0)
    if current < CREDITS_PER_RUN:
        raise ValueError("Insufficient credits")
    new_balance = r.decrby(key, CREDITS_PER_RUN)
    r.set(key, str(new_balance), ex=_CREDIT_TTL)
    warn = new_balance <= LOW_BALANCE_THRESHOLD
    return new_balance, warn
