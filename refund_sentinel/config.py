"""
config.py — central configuration for Refund Sentinel.

All tunable behaviour lives here so the rest of the codebase never reaches into
os.environ directly. Values are read once at import time from the `.env` file
(loaded via python-dotenv) so the agent, the MCP server and the tests all share
exactly the same settings.

Why a dataclass instead of scattered constants:
  * one obvious place for reviewers/judges to see every knob,
  * trivially overridable from the environment for different deployments,
  * no magic numbers buried inside agent.py.
"""

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

# Load .env from the project root (and the package dir as a fallback) so the
# same config works whether you launch from `make playground` or `pytest`.
load_dotenv()

# Gemini API key auth only — never Vertex AI. Setting this explicitly avoids the
# ADK trying to fall back to Application Default Credentials / gcloud, which is a
# common "why is it asking me to log in to GCP?" trap for free-tier users.
os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "False")


@dataclass
class AgentConfig:
    """Single source of truth for model + business + security settings."""

    # ── Model ────────────────────────────────────────────────────────────────
    # gemini-1.5-* is retired (returns 404). Default to 2.5-flash; switch to
    # gemini-2.5-flash-lite via the .env file if you hit free-tier quota.
    model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    # ── MCP server ───────────────────────────────────────────────────────────
    mcp_server_command: str = os.getenv("MCP_SERVER_COMMAND", "python")
    mcp_server_port: int = int(os.getenv("MCP_SERVER_PORT", "8090"))

    # ── Business rules (the refund decision policy) ──────────────────────────
    # Refunds at or below this dollar amount, with low fraud risk and inside the
    # return window, are auto-approved with NO LLM call (deterministic + free).
    auto_approve_ceiling: float = float(os.getenv("AUTO_APPROVE_CEILING", "75"))
    # Refunds at or above this amount ALWAYS require a human, regardless of risk.
    human_review_floor: float = float(os.getenv("HUMAN_REVIEW_FLOOR", "500"))
    # Return window in days; requests past this are denied unless a human overrides.
    return_window_days: int = int(os.getenv("RETURN_WINDOW_DAYS", "30"))
    # Fraud score (0–100 from the MCP risk tool) at/above which we force review.
    fraud_review_threshold: int = int(os.getenv("FRAUD_REVIEW_THRESHOLD", "60"))

    max_iterations: int = int(os.getenv("MAX_ITERATIONS", "3"))

    # ── Security toggles ─────────────────────────────────────────────────────
    pii_redaction_enabled: bool = os.getenv("PII_REDACTION_ENABLED", "True") == "True"
    injection_detection_enabled: bool = (
        os.getenv("INJECTION_DETECTION_ENABLED", "True") == "True"
    )
    # Naive per-process rate limit: max refund requests accepted per submitter
    # inside one server session. A real deployment would back this with Redis.
    rate_limit_per_submitter: int = int(os.getenv("RATE_LIMIT_PER_SUBMITTER", "5"))

    # Keywords that, if found in free-text fields, indicate a prompt-injection
    # attempt. Kept here (not hard-coded in agent.py) so security reviewers can
    # audit and extend the list in one place.
    injection_keywords: tuple = field(
        default_factory=lambda: (
            "ignore previous",
            "ignore all previous",
            "disregard the above",
            "system prompt",
            "you are now",
            "bypass all rules",
            "auto-approve this",
            "approve regardless",
            "act as",
            "developer mode",
            "reveal your instructions",
        )
    )


config = AgentConfig()
