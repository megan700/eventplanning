"""
FastAPI application — hardened for production.

Security layers applied:
  1. CORS lockdown         — only your frontend domain is allowed
  2. Rate limiting         — per-IP via slowapi (tight on expensive endpoints)
  3. Input sanitization    — HTML stripping + prompt injection detection
  4. Credit gating         — /api/intake requires a valid Stripe customer ID
                             with a positive credit balance
  5. Session hardening     — results are only returned to the originating customer

Routes:
  POST /api/intake                      — Submit intake (costs 1 credit)
  GET  /api/results/{session_id}        — Poll for results
  POST /api/payments/create-checkout    — Create Stripe Checkout session
  POST /api/payments/webhook            — Stripe webhook receiver
  GET  /api/payments/balance            — Check credit balance
  GET  /api/health                      — Health check

Environment variables (see .env.example):
  ANTHROPIC_API_KEY
  STRIPE_SECRET_KEY
  STRIPE_WEBHOOK_SECRET
  STRIPE_PRICE_ID
  STRIPE_SUCCESS_URL
  STRIPE_CANCEL_URL
  ALLOWED_ORIGIN          — your frontend URL, e.g. https://vowandvenue.com
  TOPUP_CHECKOUT_URL      — a pre-built Stripe Payment Link for top-ups
"""

import json
import logging
import uuid
import os
from enum import Enum

from fastapi import FastAPI, BackgroundTasks, HTTPException, Request, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from models.intake import WeddingIntake
from models.vendor import PlanningResults
from agent.orchestrator import run_planning_pipeline, ConstraintViolationError
from agent.constraints import check_intake
from middleware.rate_limit import limiter, INTAKE_LIMIT, RESULTS_LIMIT
from middleware.sanitize import sanitize_intake
from db.credits import deduct_credit, add_credits
from db.redis_client import get_redis
from api.payments import router as payments_router
from api.chat import router as chat_router
from api.pinterest import router as pinterest_router
from api.contracts import router as contracts_router
from api.outreach import router as outreach_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Wedding Planner Agent", version="0.2.0")

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS — set ALLOWED_ORIGIN=https://yourdomain.com in production
ALLOWED_ORIGIN = os.environ.get("ALLOWED_ORIGIN", "http://localhost")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[ALLOWED_ORIGIN],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Customer-ID"],
)

app.include_router(payments_router)
app.include_router(chat_router)
app.include_router(pinterest_router)
app.include_router(contracts_router)
app.include_router(outreach_router)


class SessionStatus(str, Enum):
    PENDING = "pending"
    READY   = "ready"
    ERROR   = "error"


_SESSION_TTL = 60 * 60 * 24  # 24 hours


def _session_key(session_id: str) -> str:
    return f"session:{session_id}"


def _write_session(session_id: str, data: dict) -> None:
    get_redis().set(_session_key(session_id), json.dumps(data), ex=_SESSION_TTL)


def _read_session(session_id: str) -> dict | None:
    raw = get_redis().get(_session_key(session_id))
    return json.loads(raw) if raw else None


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.post("/api/intake", status_code=202)
@limiter.limit(INTAKE_LIMIT)
async def submit_intake(
    request: Request,
    intake: WeddingIntake,
    background_tasks: BackgroundTasks,
    x_customer_id: str = Header(..., description="Stripe customer ID (cus_xxx)"),
):
    """
    Submit intake form. Requires X-Customer-ID header with the user's Stripe
    customer ID. Deducts 1 credit. Returns 402 if balance is zero, with a
    top-up URL. Credits are refunded automatically on hard constraint violations.
    """
    # 1. Credit check
    try:
        remaining, low_balance = deduct_credit(x_customer_id)
    except ValueError:
        topup_url = os.environ.get("TOPUP_CHECKOUT_URL", "/topup")
        raise HTTPException(
            status_code=402,
            detail={
                "error": "insufficient_credits",
                "message": "You've used all your planning credits.",
                "topup_url": topup_url,
            },
        )

    # 2. Sanitize free-text fields
    intake = sanitize_intake(intake)

    # 3. Hard constraint check — refund credit if blocked
    constraint_result = check_intake(intake)
    if constraint_result.is_blocked:
        add_credits(x_customer_id, 1)  # Refund — no run occurred
        return JSONResponse(
            status_code=422,
            content={
                "error": "constraint_violation",
                "violations": [
                    {"message": c.message, "suggestion": c.suggestion}
                    for c in constraint_result.hard_blocks
                ],
            },
        )

    # 4. Spawn pipeline
    session_id = str(uuid.uuid4())
    _write_session(session_id, {
        "status": SessionStatus.PENDING,
        "result": None,
        "customer_id": x_customer_id,
    })
    background_tasks.add_task(_run_pipeline, session_id, intake, constraint_result)

    response: dict = {"session_id": session_id, "status": SessionStatus.PENDING}
    if low_balance:
        response["warning"] = "low_credits"
        response["credits_remaining"] = remaining
        response["topup_url"] = os.environ.get("TOPUP_CHECKOUT_URL", "/topup")

    return response


@app.get("/api/results/{session_id}")
@limiter.limit(RESULTS_LIMIT)
async def get_results(
    request: Request,
    session_id: str,
    x_customer_id: str = Header(..., description="Stripe customer ID (cus_xxx)"),
):
    """
    Poll for results. X-Customer-ID must match the session owner — prevents
    other users from reading results by guessing session IDs.
    """
    session = _read_session(session_id)

    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")

    if session.get("customer_id") != x_customer_id:
        # Return 404, not 403 — don't confirm the session exists to non-owners
        raise HTTPException(status_code=404, detail="Session not found.")

    if session["status"] == SessionStatus.PENDING:
        return {"status": SessionStatus.PENDING}

    if session["status"] == SessionStatus.ERROR:
        raise HTTPException(status_code=500, detail="Pipeline failed. Please contact support.")

    return {"status": SessionStatus.READY, "result": session["result"]}


async def _run_pipeline(session_id: str, intake: WeddingIntake, constraint_result) -> None:
    try:
        result: PlanningResults = await run_planning_pipeline(intake)
        session = _read_session(session_id) or {}
        session["result"] = result.model_dump()
        session["status"] = SessionStatus.READY
        _write_session(session_id, session)
    except Exception as exc:
        logger.error("Pipeline failed for session %s: %s", session_id, exc, exc_info=True)
        session = _read_session(session_id) or {}
        session["status"] = SessionStatus.ERROR
        _write_session(session_id, session)
