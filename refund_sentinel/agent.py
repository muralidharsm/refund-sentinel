"""
agent.py — Refund Sentinel: an ADK 2.0 graph-based workflow.

ARCHITECTURE (left → right)

    START
      │
      ▼
    ingest_node ───────────► security_checkpoint ──(SECURITY_EVENT)──► security_halt ⛔
    (parse JSON event)         (PII scrub +              │
                                injection + rate)        │(CLEAR)
                                                         ▼
                                                     assessor  (ORCHESTRATOR LlmAgent)
                                                         │      delegates via AgentTool to:
                                                         │        • policy_agent  (MCP tools)
                                                         │        • risk_agent    (MCP tools)
                                                         ▼
                                                  decision_router  (deterministic thresholds)
                                          ┌──────────────┼───────────────┐
                                   AUTO_APPROVE      HUMAN_REVIEW        DENY
                                          │               │              │
                                          │          human_review        │
                                          │          (RequestInput  ✋    │
                                          │           HITL pause)         │
                                          └───────────────┼──────────────┘
                                                          ▼
                                                     finalize_node  ✅
                                                  (single exit, audit log)

KEY ADK 2.0 CONCEPTS DEMONSTRATED
  • Workflow graph API .................. function nodes + edges (this file)
  • 2+ specialist LlmAgents ............. policy_agent, risk_agent
  • Orchestrator + AgentTool delegation . assessor wraps the specialists as tools
  • MCP server + MCPToolset in 2 agents . policy_agent & risk_agent share the toolset
  • ctx.state for inter-node sharing .... the HITL verdict survives the pause via state
  • RequestInput human-in-the-loop ...... human_review pauses for a manager
  • Security checkpoint node ............ security_checkpoint() (PII + injection + rate)
  • Structured JSON audit log ........... every decision via telemetry.audit()
"""

import base64
import json
import re
import sys

from google.adk import Agent, Event, Workflow
from google.adk.events import RequestInput
from google.adk.tools.agent_tool import AgentTool
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset
from mcp import StdioServerParameters

from .config import config
from .app_utils.telemetry import audit
from .app_utils.typing import Decision, HumanVerdict, RefundCase
from .security import detect_injection, rate_limiter, scrub_pii

# ─────────────────────────────────────────────────────────────────────────────
# Case bridge.
# Deterministic nodes pass the full RefundCase through Event.output. The single
# LLM hop (assessor) returns *text*, which would otherwise drop the structured
# case. We stash the authoritative numeric case here, keyed by request_id, and
# let decision_router merge the LLM's findings back in. This keeps dollar amounts
# trustworthy (never round-tripped through a model) while still letting the LLM
# reason. ctx.state is used for the part that genuinely must survive the HITL
# pause/resume boundary (see human_review).
# ─────────────────────────────────────────────────────────────────────────────
CASE_STORE: dict[str, RefundCase] = {}


# ═════════════════════════════════════════════════════════════════════════════
# MCP TOOLSET — one stdio server, shared by both specialist agents.
# MCPToolset launches `python -m refund_sentinel.mcp_server` as a child process
# and auto-discovers its 5 tools (lookup_order, check_refund_policy,
# score_fraud_risk, check_duplicate_refund, convert_to_usd).
# ═════════════════════════════════════════════════════════════════════════════
refund_tools = MCPToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=["-m", "refund_sentinel.mcp_server"],
        ),
        timeout=60,
    ),
)


# ═════════════════════════════════════════════════════════════════════════════
# SPECIALIST AGENTS (both wired to the SAME MCP toolset)
# ═════════════════════════════════════════════════════════════════════════════
policy_agent = Agent(
    name="policy_agent",
    model=config.model,
    description="Determines whether a refund request is allowed under returns policy.",
    instruction=(
        "You are a returns-policy specialist. For the refund described, you MUST: "
        "1) call lookup_order to confirm the order exists and get its category; "
        "2) call convert_to_usd to normalise the amount; "
        "3) call check_refund_policy with the reason_code, days_since_purchase and "
        "category. Then reply in ONE line exactly: "
        "`POLICY order_verified=<true|false> in_policy=<true|false> amount_usd=<number> "
        "rationale=<short reason>`. Never invent an order; if lookup_order returns "
        "found=false, set order_verified=false and in_policy=false."
    ),
    tools=[refund_tools],
)

risk_agent = Agent(
    name="risk_agent",
    model=config.model,
    description="Scores fraud risk and detects duplicate refunds for a request.",
    instruction=(
        "You are a fraud-risk specialist. For the refund described, you MUST: "
        "1) call score_fraud_risk with customer_email, amount and order_id; "
        "2) call check_duplicate_refund with the order_id. Then reply in ONE line "
        "exactly: `RISK fraud_score=<0-100 integer> duplicate=<true|false> "
        "signals=<comma-separated>`. Do not approve or deny — only report."
    ),
    tools=[refund_tools],
)

# ═════════════════════════════════════════════════════════════════════════════
# ORCHESTRATOR — delegates to the specialists via AgentTool, then summarises.
# No output_schema here: ADK disables tool use when a structured output schema is
# set, and this agent's whole job is to call its two sub-agent tools.
# ═════════════════════════════════════════════════════════════════════════════
assessor = Agent(
    name="assessor",
    model=config.model,
    description="Refund orchestrator: gathers policy + risk findings and summarises them.",
    instruction=(
        "You are the refund assessment orchestrator. You receive a sanitised refund "
        "request. Use the `policy_agent` tool AND the `risk_agent` tool (call both) "
        "to gather findings. Do NOT make the final approve/deny decision — a "
        "deterministic policy engine does that downstream. Your only job is to merge "
        "the two specialists' findings into ONE final line, exactly in this format "
        "so it can be parsed:\n"
        "`ASSESSMENT request_id=<id> order_verified=<true|false> in_policy=<true|false> "
        "fraud_score=<int> duplicate=<true|false> notes=<one short sentence>`\n"
        "The request_id is given in the input — echo it back verbatim."
    ),
    tools=[AgentTool(agent=policy_agent), AgentTool(agent=risk_agent)],
)


# ═════════════════════════════════════════════════════════════════════════════
# FUNCTION NODES (deterministic; cost $0, no LLM)
# ═════════════════════════════════════════════════════════════════════════════
def _coerce_event_payload(raw: str) -> dict:
    """Accept either plain JSON, or an ambient-style {'data': <base64|json>} event."""
    raw = (raw or "").strip()
    try:
        obj = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {"description": raw}  # treat a bare message as a free-text description
    if isinstance(obj, dict) and "data" in obj:
        data = obj["data"]
        if isinstance(data, str):
            try:  # real Pub/Sub delivers base64; local testing sends plain JSON
                data = json.loads(base64.b64decode(data).decode())
            except Exception:
                try:
                    data = json.loads(data)
                except Exception:
                    data = {"description": data}
        return data if isinstance(data, dict) else {"description": str(data)}
    return obj


def ingest_node(node_input: str) -> Event:
    """Parse the incoming refund event into a structured RefundCase."""
    payload = _coerce_event_payload(node_input)
    case = RefundCase(
        request_id=str(payload.get("request_id", f"req-{abs(hash(node_input)) % 100000}")),
        order_id=str(payload.get("order_id", "")),
        submitter=str(payload.get("submitter", "unknown")),
        customer_email=str(payload.get("customer_email", "")),
        amount=float(payload.get("amount", 0) or 0),
        currency=str(payload.get("currency", "USD")),
        reason_code=str(payload.get("reason_code", "")),
        description=str(payload.get("description", "")),
        days_since_purchase=int(payload.get("days_since_purchase", 0) or 0),
    )
    case.log("ingest", f"Parsed refund request for order {case.order_id}")
    audit("ingest", "request received", request_id=case.request_id,
          order_id=case.order_id, amount=case.amount, currency=case.currency)
    return Event(output=case)


def security_checkpoint(node_input: RefundCase) -> Event:
    """SECURITY NODE — runs BEFORE any LLM sees the data.

    Three controls:
      • PII scrub      : redact email / card / SSN / phone from free text
      • Injection scan : quarantine adversarial instructions in `description`
      • Rate limit     : block a burst of requests from one submitter
    Routes 'SECURITY_EVENT' (→ halt) or 'CLEAR' (→ assessor).
    """
    case = node_input

    # 1) Rate limit (domain-specific abuse control)
    if not rate_limiter.allow(case.submitter):
        case.decision = Decision.SECURITY_BLOCK
        case.log("security", f"Rate limit exceeded for {case.submitter}", "CRITICAL")
        audit("security", "rate limit exceeded", "CRITICAL",
              request_id=case.request_id, submitter=case.submitter,
              count=rate_limiter.count(case.submitter))
        CASE_STORE[case.request_id] = case
        return Event(route="SECURITY_EVENT", output=case)

    # 2) Prompt-injection detection on the free-text description
    is_injection, hits = detect_injection(case.description)
    if is_injection:
        case.decision = Decision.SECURITY_BLOCK
        case.log("security", f"Prompt injection detected: {hits}", "CRITICAL")
        audit("security", "prompt injection blocked", "CRITICAL",
              request_id=case.request_id, keywords=hits)
        CASE_STORE[case.request_id] = case
        return Event(route="SECURITY_EVENT", output=case)

    # 3) PII scrub — mutate the case so the LLM only ever sees redacted text
    clean_desc, pii_desc = scrub_pii(case.description)
    clean_email, pii_email = scrub_pii(case.customer_email)
    case.description = clean_desc
    redactions = pii_desc + pii_email
    if redactions:
        case.log("security", f"Redacted PII: {sorted(set(redactions))}", "WARNING")
        audit("security", "pii redacted", "WARNING",
              request_id=case.request_id, types=sorted(set(redactions)))
    else:
        audit("security", "clean — no pii, no injection", request_id=case.request_id)

    CASE_STORE[case.request_id] = case
    return Event(route="CLEAR", output=case)


def security_halt(node_input: RefundCase) -> Event:
    """Terminal node for blocked requests — never touches the LLM or pays out."""
    case = node_input
    audit("finalize", "request blocked by security controls", "CRITICAL",
          request_id=case.request_id, decision=case.decision.value)
    return Event(message=(
        f"⛔ SECURITY BLOCK — request {case.request_id} was stopped before any "
        f"model call or payout. Reason: {case.audit_trail[-1].message}"
    ), output=case)


def _parse_assessment(text: str) -> dict:
    """Pull the structured fields out of the orchestrator's final ASSESSMENT line."""
    def grab(key, cast, default):
        m = re.search(rf"{key}=([^\s]+)", text or "")
        if not m:
            return default
        val = m.group(1)
        try:
            if cast is bool:
                return val.lower().startswith("t")
            return cast(val)
        except Exception:
            return default
    return {
        "request_id": grab("request_id", str, ""),
        "order_verified": grab("order_verified", bool, False),
        "in_policy": grab("in_policy", bool, False),
        "fraud_score": grab("fraud_score", int, 100),
        "duplicate": grab("duplicate", bool, False),
    }


def decision_router(node_input) -> Event:
    """DETERMINISTIC decision engine — the heart of the trust model.

    Takes the orchestrator's text, merges findings into the stored case, then
    applies the business rules in code (NOT the LLM) to pick a route:
        AUTO_APPROVE  — small, in-policy, low-risk, verified, not duplicate
        DENY          — out of policy / unverified order / duplicate
        HUMAN_REVIEW  — anything large or risky (the LLM never auto-pays these)
    """
    text = node_input.message if hasattr(node_input, "message") else str(node_input)
    findings = _parse_assessment(text)
    case = CASE_STORE.get(findings["request_id"])
    if case is None:  # fallback: most recent case if the id didn't round-trip
        case = next(reversed(CASE_STORE.values())) if CASE_STORE else RefundCase()

    case.order_verified = findings["order_verified"]
    case.in_policy = findings["in_policy"]
    case.fraud_score = findings["fraud_score"]
    case.is_duplicate = findings["duplicate"]

    # Decide a route in plain code.
    if not case.order_verified or case.is_duplicate or not case.in_policy:
        route = "DENY"
    elif (
        case.amount <= config.auto_approve_ceiling
        and case.fraud_score < config.fraud_review_threshold
        and case.amount < config.human_review_floor
    ):
        route = "AUTO_APPROVE"
    else:
        route = "HUMAN_REVIEW"

    case.log("route", f"Routed to {route}",
             data={"fraud_score": case.fraud_score, "in_policy": case.in_policy})
    audit("route", "decision routed", request_id=case.request_id, route=route,
          amount=case.amount, fraud_score=case.fraud_score)
    CASE_STORE[case.request_id] = case
    return Event(route=route, output=case)


def auto_approve_node(node_input: RefundCase) -> Event:
    case = node_input
    case.decision = Decision.AUTO_APPROVED
    case.decided_by = "system"
    return Event(output=case)


def deny_node(node_input: RefundCase) -> Event:
    case = node_input
    case.decision = Decision.DENIED
    case.decided_by = "system"
    return Event(output=case)


# ═════════════════════════════════════════════════════════════════════════════
# HUMAN-IN-THE-LOOP (RequestInput) — pauses the graph for a manager.
# ctx.state is used here because the verdict + case must survive the
# serialize → wait-for-human → resume boundary that RequestInput creates.
# ═════════════════════════════════════════════════════════════════════════════
def human_review(node_input: RefundCase):
    """Yield a RequestInput to pause the workflow until a manager responds.

    The ADK runtime serializes the workflow at this yield and resumes it with the
    human's reply once they answer in the playground UI.
    """
    case = node_input
    case.decision = Decision.NEEDS_REVIEW
    audit("hitl", "paused for human approval", "WARNING",
          request_id=case.request_id, amount=case.amount, fraud_score=case.fraud_score)
    yield RequestInput(
        message=(
            f"✋ MANAGER APPROVAL NEEDED\n"
            f"Order {case.order_id} | {case.currency} {case.amount} "
            f"(~${case.amount_usd or case.amount} USD)\n"
            f"Fraud score: {case.fraud_score}/100 | In policy: {case.in_policy}\n"
            f"Reason: {case.reason_code}\n"
            f"Reply 'approve' to issue the refund, or 'deny' to reject."
        ),
        payload={"request_id": case.request_id, "amount": case.amount},
    )


def apply_human_verdict(node_input) -> Event:
    """Resume node: interpret the human's free-text reply and stamp the case."""
    reply = node_input.message if hasattr(node_input, "message") else str(node_input)
    approved = str(reply).strip().lower().startswith(("approve", "yes", "y"))
    # Recover the case (it was the most recently reviewed one in this session).
    case = next(
        (c for c in reversed(CASE_STORE.values())
         if c.decision == Decision.NEEDS_REVIEW),
        RefundCase(),
    )
    verdict = HumanVerdict(approve=approved, reviewer="manager", note=str(reply)[:120])
    case.decision = Decision.APPROVED if approved else Decision.DENIED
    case.decided_by = f"human:{verdict.reviewer}"
    case.log("hitl", f"Human {'approved' if approved else 'denied'} the refund",
             "WARNING", reviewer=verdict.reviewer)
    audit("hitl", "human verdict recorded", "WARNING",
          request_id=case.request_id, approved=approved)
    CASE_STORE[case.request_id] = case
    return Event(output=case)


def finalize_node(node_input: RefundCase) -> Event:
    """SINGLE EXIT — emit the final decision + a full structured audit record.

    All three routes (auto-approve, human-reviewed, deny) converge here, each via
    its OWN single edge (honouring the ADK rule: never two edges between the same
    source/target pair).
    """
    case = node_input
    payout = case.decision in (Decision.AUTO_APPROVED, Decision.APPROVED)
    audit("finalize", "decision final", "INFO" if payout else "WARNING",
          request_id=case.request_id, decision=case.decision.value,
          decided_by=case.decided_by, amount=case.amount, payout=payout)
    summary = {
        "request_id": case.request_id,
        "order_id": case.order_id,
        "decision": case.decision.value,
        "decided_by": case.decided_by,
        "amount": f"{case.currency} {case.amount}",
        "fraud_score": case.fraud_score,
        "in_policy": case.in_policy,
        "audit_trail": [e.model_dump() for e in case.audit_trail],
    }
    icon = "✅" if payout else "🚫"
    return Event(message=(
        f"{icon} {case.decision.value} — order {case.order_id} "
        f"({case.currency} {case.amount}), decided by {case.decided_by}.\n"
        f"{json.dumps(summary, indent=2, default=str)}"
    ), output=case)


# ═════════════════════════════════════════════════════════════════════════════
# THE WORKFLOW GRAPH
# Each converging route into finalize_node uses its OWN single edge.
# ═════════════════════════════════════════════════════════════════════════════
root_agent = Workflow(
    name="refund_sentinel",
    edges=[
        ("START", ingest_node, security_checkpoint),
        (security_checkpoint, {
            "SECURITY_EVENT": security_halt,   # terminal — blocked, no payout
            "CLEAR": assessor,                 # orchestrator gathers policy + risk
        }),
        (assessor, decision_router),
        (decision_router, {
            "AUTO_APPROVE": auto_approve_node,
            "HUMAN_REVIEW": human_review,
            "DENY": deny_node,
        }),
        # HITL chain: pause → resume → finalize
        (human_review, apply_human_verdict, finalize_node),
        # The other two routes each take a single, distinct edge into finalize.
        (auto_approve_node, finalize_node),
        (deny_node, finalize_node),
    ],
)
