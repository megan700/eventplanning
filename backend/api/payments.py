"""
api/payments.py

Stripe integration for one-time credit purchases.

Flow:
  1. POST /api/payments/create-checkout
       → Creates a Stripe Checkout session (hosted by Stripe, PCI handled by them).
       → Returns a checkout_url the frontend redirects the user to.
       → Stripe Checkout collects payment — your server never sees card data.

  2. Stripe webhooks POST /api/payments/webhook on successful payment.
       → Verifies the webhook signature (prevents spoofed events).
       → Adds CREDITS_PER_PURCHASE to the customer's balance in the credit ledger.

  3. GET /api/payments/balance?customer_id=cus_xxx
       → Returns the current credit balance for display in the UI.

Environment variables required (add to .env):
  STRIPE_SECRET_KEY          — your Stripe secret key (sk_live_... or sk_test_...)
  STRIPE_WEBHOOK_SECRET      — from `stripe listen --forward-to` or the Stripe dashboard
  STRIPE_PRICE_ID            — the Price ID of your one-time product (price_...)
  STRIPE_SUCCESS_URL         — where to send the user after payment (your results or dashboard page)
  STRIPE_CANCEL_URL          — where to send the user if they abandon checkout
"""

import os
import logging

import stripe
from fastapi import APIRouter, HTTPException, Request, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from db.credits import add_credits, get_credits, CREDITS_PER_PURCHASE
from middleware.rate_limit import limiter, PAYMENTS_LIMIT

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/payments", tags=["payments"])

stripe.api_key = os.environ.get("STRIPE_SECRET_KEY", "")


# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------

class CheckoutRequest(BaseModel):
    customer_email: str


class CheckoutResponse(BaseModel):
    checkout_url: str
    session_id: str


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.post("/create-checkout", response_model=CheckoutResponse)
@limiter.limit(PAYMENTS_LIMIT)
async def create_checkout(request: Request, body: CheckoutRequest):
    """
    Create a Stripe Checkout session for a one-time credit purchase.
    The user is redirected to Stripe's hosted payment page — we never
    handle card data on our servers.
    """
    price_id = os.environ.get("STRIPE_PRICE_ID")
    if not price_id:
        raise HTTPException(status_code=500, detail="Payment system not configured.")

    try:
        session = stripe.checkout.Session.create(
            payment_method_types=["card"],
            mode="payment",
            customer_email=body.customer_email,
            line_items=[{
                "price": price_id,
                "quantity": 1,
            }],
            success_url=os.environ.get("STRIPE_SUCCESS_URL", "http://localhost/success"),
            cancel_url=os.environ.get("STRIPE_CANCEL_URL", "http://localhost/cancel"),
            metadata={
                # Stored on the Stripe session so we can retrieve it in the webhook
                "credits_to_grant": str(CREDITS_PER_PURCHASE),
            },
        )
    except stripe.StripeError as e:
        logger.error("Stripe error creating checkout session: %s", e)
        raise HTTPException(status_code=502, detail="Payment provider error. Please try again.")

    return CheckoutResponse(checkout_url=session.url, session_id=session.id)


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(None, alias="stripe-signature"),
):
    """
    Receive and verify Stripe webhook events.

    Only processes checkout.session.completed — the event fired when a
    customer successfully completes payment. All other event types are
    acknowledged (200) and ignored.

    Stripe signs every webhook with STRIPE_WEBHOOK_SECRET. We verify the
    signature before processing anything — this prevents spoofed events
    from granting credits without a real payment.
    """
    webhook_secret = os.environ.get("STRIPE_WEBHOOK_SECRET")
    if not webhook_secret:
        raise HTTPException(status_code=500, detail="Webhook secret not configured.")

    payload = await request.body()

    try:
        event = stripe.Webhook.construct_event(
            payload, stripe_signature, webhook_secret
        )
    except stripe.SignatureVerificationError:
        logger.warning("Invalid Stripe webhook signature — request rejected.")
        raise HTTPException(status_code=400, detail="Invalid webhook signature.")
    except Exception as e:
        logger.error("Webhook parse error: %s", e)
        raise HTTPException(status_code=400, detail="Malformed webhook payload.")

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        customer_id = session.get("customer")
        customer_email = session.get("customer_email", "")
        credits_to_grant = int(session.get("metadata", {}).get("credits_to_grant", CREDITS_PER_PURCHASE))

        if not customer_id:
            logger.error("Webhook: checkout.session.completed missing customer ID")
            return JSONResponse({"status": "ignored"})

        new_balance = add_credits(customer_id, credits_to_grant, email=customer_email)
        logger.info(
            "Granted %d credit(s) to customer %s. New balance: %d",
            credits_to_grant, customer_id, new_balance,
        )

    # Always return 200 — Stripe retries on non-2xx responses
    return JSONResponse({"status": "ok"})


@router.get("/balance")
@limiter.limit(PAYMENTS_LIMIT)
async def get_balance(request: Request, customer_id: str):
    """Return the current credit balance for a Stripe customer ID."""
    balance = get_credits(customer_id)
    return {"customer_id": customer_id, "credits": balance}
