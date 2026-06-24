"""
fast_api_app.py — ambient (event-driven) entry point.

`make playground` is the interactive way to drive the agent. This module is the
*ambient* counterpart: a tiny FastAPI surface that accepts refund events the way
a Pub/Sub push subscription or a webhook would deliver them. It runs the
deterministic security pre-screen synchronously (no LLM, no quota) and hands
CLEAR events to the full ADK graph.

Run locally with:  make run     (→ http://localhost:8000/docs)

Note on the LLM hop: the full graph (assessor + specialists + HITL) is served by
the ADK runtime (`adk web` / Agent Runtime). This ambient surface deliberately
exposes the *security gate* so you can demo PII-redaction and injection-blocking
over plain HTTP without spending any model quota.
"""

import json

from fastapi import FastAPI
from pydantic import BaseModel

from .agent import ingest_node, security_checkpoint
from .app_utils.typing import Decision

app = FastAPI(title="Refund Sentinel — Ambient Gateway", version="1.0.0")


class RefundEvent(BaseModel):
    """Incoming event envelope (mirrors a Pub/Sub push message)."""
    data: dict | str


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok", "service": "refund-sentinel"}


@app.post("/events")
def receive_event(event: RefundEvent) -> dict:
    """Accept a refund event, run the security gate, and report the outcome.

    Returns the redacted case + whether it CLEARed the security checkpoint. Full
    policy/risk assessment and HITL happen in the ADK graph downstream.
    """
    raw = json.dumps({"data": event.data})
    parsed = ingest_node(raw)            # → Event(output=RefundCase)
    gated = security_checkpoint(parsed.output)  # → Event(route=..., output=case)
    case = gated.output
    return {
        "request_id": case.request_id,
        "security_route": gated.route,
        "blocked": case.decision == Decision.SECURITY_BLOCK,
        "redacted_description": case.description,
        "audit_trail": [e.model_dump() for e in case.audit_trail],
    }
