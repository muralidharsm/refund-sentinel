"""
app_utils/typing.py — the data contracts that travel through the workflow graph.

In an ADK 2.0 graph workflow, the output of one node becomes the `node_input` of
the next (see https://adk.dev/graphs/). We pass a single, growing `RefundCase`
object down the graph so every node reads/writes the same structured state
instead of juggling loose dicts. This is also what lets the security node strip
PII *once*, early, and have every downstream node see only the clean version.
"""

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class Decision(str, Enum):
    """Terminal outcomes for a refund request."""

    AUTO_APPROVED = "AUTO_APPROVED"      # cheap, low-risk, in-policy → no human
    APPROVED = "APPROVED"                # human approved a flagged case
    DENIED = "DENIED"                    # out of policy / human rejected
    NEEDS_REVIEW = "NEEDS_REVIEW"        # transient: waiting on a human
    SECURITY_BLOCK = "SECURITY_BLOCK"    # injection / abuse → never reaches LLM


class AuditEntry(BaseModel):
    """One structured line in the tamper-evident decision log."""

    stage: str
    severity: str = "INFO"               # INFO | WARNING | CRITICAL
    message: str
    data: dict = Field(default_factory=dict)


class RefundCase(BaseModel):
    """The single object passed between every node in the graph."""

    # ── Raw intake ───────────────────────────────────────────────────────────
    request_id: str = ""
    order_id: str = ""
    submitter: str = ""                  # employee/agent email handling the ticket
    customer_email: str = ""
    amount: float = 0.0
    currency: str = "USD"
    reason_code: str = ""                # e.g. DAMAGED, NOT_AS_DESCRIBED, LATE
    description: str = ""                # free text — the prompt-injection surface
    days_since_purchase: int = 0

    # ── Filled in by MCP tools / agents as the case moves through the graph ──
    amount_usd: Optional[float] = None
    order_verified: Optional[bool] = None
    in_policy: Optional[bool] = None
    fraud_score: Optional[int] = None
    is_duplicate: Optional[bool] = None
    policy_rationale: str = ""
    risk_rationale: str = ""

    # ── Decision + provenance ────────────────────────────────────────────────
    decision: Decision = Decision.NEEDS_REVIEW
    decided_by: str = "system"           # "system" | "human:<reviewer>"
    audit_trail: List[AuditEntry] = Field(default_factory=list)

    def log(self, stage: str, message: str, severity: str = "INFO", **data) -> None:
        """Append a structured audit entry that rides along inside the case."""
        self.audit_trail.append(
            AuditEntry(stage=stage, severity=severity, message=message, data=data)
        )


class HumanVerdict(BaseModel):
    """Shape we ask a human reviewer to return at the HITL pause."""

    approve: bool
    reviewer: str = "manager"
    note: str = ""
