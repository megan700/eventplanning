"""
api/chat.py

Conversational intake endpoint.

Replaces the old single-shot POST /api/intake with a stateful chat flow.

Routes:
  POST /api/chat/start                    — Start a new conversation session
  POST /api/chat/{session_id}/message     — Send a user message, get bot reply
  POST /api/chat/{session_id}/submit      — Finalize intake and kick off pipeline
  GET  /api/chat/{session_id}/state       — Inspect current parsed intake state

Flow:
  1. Client calls /start → gets session_id + first bot question
  2. Client sends messages one at a time → gets bot reply + updated intake state
  3. When is_complete=True in the response, client calls /submit
  4. Pipeline runs (same as before); client polls /api/results/{session_id}

The parser (agent/parser.py) does the NLP on each turn using Haiku.
Completeness is checked after every extraction.
"""

import logging
import uuid
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Header
from pydantic import BaseModel

from agent.parser import extract_fields, next_question, is_complete
from agent.constraints import check_intake
from models.intake import WeddingIntake
from models.pinterest import StyleSignals
from middleware.rate_limit import limiter, INTAKE_LIMIT
from middleware.sanitize import sanitize_intake

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])

# In-memory session store — keyed by session_id
# Each entry: { history, intake, customer_id }
_chat_sessions: dict[str, dict] = {}

OPENING_MESSAGE = (
    "Hi — I'm here to help you find the right vendors for your wedding. "
    "Let's start simple: where are you thinking of getting married?"
)


# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------

class MessageRequest(BaseModel):
    content: str


class SubmitRequest(BaseModel):
    style_signals: Optional[StyleSignals] = None


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    intake_state: dict          # Current parsed fields (for debug / UI display)
    is_complete: bool
    multi_venue_detected: bool  # True when a house-of-worship ceremony is flagged


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.post("/start", response_model=ChatResponse)
@limiter.limit("30/hour")
async def start_chat(
    request: Request,
    x_customer_id: str = Header(...),
):
    """Open a new conversation. Returns the first bot question."""
    session_id = str(uuid.uuid4())
    _chat_sessions[session_id] = {
        "history": [],
        "intake": {},
        "customer_id": x_customer_id,
    }

    # Bot opens the conversation
    _chat_sessions[session_id]["history"].append({
        "role": "assistant",
        "content": OPENING_MESSAGE,
    })

    return ChatResponse(
        session_id=session_id,
        reply=OPENING_MESSAGE,
        intake_state={},
        is_complete=False,
        multi_venue_detected=False,
    )


@router.post("/{session_id}/message", response_model=ChatResponse)
@limiter.limit("60/hour")
async def send_message(
    request: Request,
    session_id: str,
    body: MessageRequest,
    x_customer_id: str = Header(...),
):
    """
    Process a user message. Returns the bot's reply and updated intake state.
    When is_complete=True the client should call /submit.
    """
    session = _get_session(session_id, x_customer_id)
    user_content = body.content.strip()

    if not user_content:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    # Append user message
    session["history"].append({"role": "user", "content": user_content})

    # Extract structured fields from the conversation
    new_fields = extract_fields(session["history"], session["intake"])
    session["intake"].update(new_fields)

    intake = session["intake"]
    complete = is_complete(intake)
    multi_venue = (
        intake.get("requires_house_of_worship", False) and
        intake.get("venue_count", 1) == 2
    )

    if complete:
        reply = (
            "That's everything I need. When you're ready, hit 'Find my vendors' "
            "and I'll start searching."
        )
    else:
        reply = next_question(session["history"], intake) or (
            "Is there anything else you'd like me to know before I start searching?"
        )

    session["history"].append({"role": "assistant", "content": reply})

    return ChatResponse(
        session_id=session_id,
        reply=reply,
        intake_state=intake,
        is_complete=complete,
        multi_venue_detected=multi_venue,
    )


@router.post("/{session_id}/submit", status_code=202)
async def submit_chat(
    request: Request,
    session_id: str,
    background_tasks: BackgroundTasks,
    body: Optional[SubmitRequest] = None,
    x_customer_id: str = Header(...),
):
    """
    Finalize the intake and kick off the planning pipeline.
    Optionally accepts style_signals from a Pinterest board analysis.
    """
    from agent.orchestrator import run_planning_pipeline, ConstraintViolationError
    from db.credits import deduct_credit, add_credits
    from api.main import _sessions, SessionStatus, _run_pipeline
    import os

    session = _get_session(session_id, x_customer_id)

    if not is_complete(session["intake"]):
        raise HTTPException(
            status_code=422,
            detail="Intake is not complete yet. Continue the conversation.",
        )

    # Build WeddingIntake from accumulated fields
    try:
        intake_data = dict(session["intake"])
        if body and body.style_signals:
            intake_data["style_signals"] = body.style_signals.model_dump()
        intake = WeddingIntake(**intake_data)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Intake validation failed: {e}")

    # Sanitize
    intake = sanitize_intake(intake)

    # Credit check
    try:
        remaining, low_balance = deduct_credit(x_customer_id)
    except ValueError:
        topup_url = os.environ.get("TOPUP_CHECKOUT_URL", "/topup")
        raise HTTPException(status_code=402, detail={
            "error": "insufficient_credits",
            "message": "You've used all your planning credits.",
            "topup_url": topup_url,
        })

    # Constraint check
    constraint_result = check_intake(intake)
    if constraint_result.is_blocked:
        add_credits(x_customer_id, 1)
        return {
            "error": "constraint_violation",
            "violations": [
                {"message": c.message, "suggestion": c.suggestion}
                for c in constraint_result.hard_blocks
            ],
        }

    # Spawn pipeline (reuses same session store as /api/results)
    _sessions[session_id] = {
        "status": SessionStatus.PENDING,
        "result": None,
        "customer_id": x_customer_id,
    }
    background_tasks.add_task(_run_pipeline, session_id, intake, constraint_result)

    response = {"session_id": session_id, "status": "pending"}
    if low_balance:
        response["warning"] = "low_credits"
        response["credits_remaining"] = remaining
        response["topup_url"] = os.environ.get("TOPUP_CHECKOUT_URL", "/topup")

    return response


@router.get("/{session_id}/state")
async def get_state(
    session_id: str,
    x_customer_id: str = Header(...),
):
    """Return the current parsed intake state for a session."""
    session = _get_session(session_id, x_customer_id)
    return {
        "intake": session["intake"],
        "is_complete": is_complete(session["intake"]),
        "history_length": len(session["history"]),
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_session(session_id: str, customer_id: str) -> dict:
    session = _chat_sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    if session["customer_id"] != customer_id:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    return session
