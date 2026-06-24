"""
mcp_server.py — the Refund Sentinel tool server (Model Context Protocol).

This is a standalone MCP server (stdio transport) built with the official MCP
Python SDK's FastMCP. The ADK agents connect to it via `MCPToolset`
(StdioConnectionParams), which means the agents discover these tools at runtime
exactly the way they'd discover any third-party MCP server — clean separation
between "what the agent can reason about" and "what actions exist in the world".

Tools exposed (all back onto in-memory mock systems for the demo; swap the bodies
for real ERP / payments / fraud-vendor calls in production):

    lookup_order            verify an order exists and fetch its facts
    check_refund_policy     decide if a reason+window combination is eligible
    score_fraud_risk        0–100 risk score for the customer/amount/order
    check_duplicate_refund  has this order already been refunded?
    convert_to_usd          normalise foreign-currency amounts for thresholds

Run it directly to watch tool calls in isolation:
    python -m refund_sentinel.mcp_server
"""

from datetime import datetime, timezone

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("refund-sentinel-tools")

# ── Mock backing systems (stand-ins for ERP / payments / fraud vendor) ───────
# In a real deployment these become calls to Shopify/Stripe/Sift/etc. Keeping
# them local makes the project fully runnable offline for judging.
_ORDERS = {
    "ORD-1001": {"total": 49.99, "currency": "USD", "category": "books", "age_days": 8},
    "ORD-1002": {"total": 320.00, "currency": "USD", "category": "electronics", "age_days": 12},
    "ORD-1003": {"total": 899.00, "currency": "USD", "category": "electronics", "age_days": 3},
    "ORD-1004": {"total": 60.00, "currency": "EUR", "category": "apparel", "age_days": 45},
}
_ALREADY_REFUNDED = {"ORD-1002"}  # this order was refunded once before
# Static FX table — a real build would call a rates API; static keeps it offline.
_FX_TO_USD = {"USD": 1.0, "EUR": 1.08, "GBP": 1.27, "INR": 0.012, "JPY": 0.0064}
# Reason codes that are categorically ineligible for an automated refund.
_INELIGIBLE_REASONS = {"CHANGED_MIND_FINAL_SALE", "DIGITAL_DOWNLOADED"}


@mcp.tool()
def lookup_order(order_id: str) -> dict:
    """Verify an order exists and return its facts (total, currency, age).

    Returns {"found": False} when the id is unknown so the agent can refuse a
    refund for a non-existent order instead of hallucinating one.
    """
    order = _ORDERS.get(order_id.strip().upper())
    if not order:
        return {"found": False, "order_id": order_id}
    return {"found": True, "order_id": order_id, **order}


@mcp.tool()
def check_refund_policy(reason_code: str, days_since_purchase: int, category: str) -> dict:
    """Decide policy eligibility for a refund request.

    Encodes the written returns policy as code: a 30-day window, with a 90-day
    grace window for DAMAGED/DEFECTIVE goods, and a hard block on final-sale and
    consumed-digital items.
    """
    reason = (reason_code or "").strip().upper()
    window = 90 if reason in {"DAMAGED", "DEFECTIVE"} else 30
    if reason in _INELIGIBLE_REASONS:
        return {"eligible": False, "rationale": f"{reason} is non-refundable by policy."}
    if days_since_purchase > window:
        return {
            "eligible": False,
            "rationale": f"Outside {window}-day window ({days_since_purchase}d elapsed).",
        }
    return {
        "eligible": True,
        "rationale": f"Within {window}-day window for reason {reason or 'UNSPECIFIED'}.",
    }


@mcp.tool()
def score_fraud_risk(customer_email: str, amount: float, order_id: str) -> dict:
    """Return a 0–100 fraud-risk score plus the signals that drove it.

    Deterministic heuristic for the demo (high-value + previously-refunded +
    disposable-domain signals). In production this proxies a fraud vendor.
    """
    score = 0
    signals = []
    if amount >= 500:
        score += 35
        signals.append("high_value")
    if order_id.strip().upper() in _ALREADY_REFUNDED:
        score += 40
        signals.append("order_previously_refunded")
    domain = customer_email.split("@")[-1].lower() if "@" in customer_email else ""
    if domain in {"mailinator.com", "guerrillamail.com", "tempmail.com"}:
        score += 30
        signals.append("disposable_email_domain")
    return {"fraud_score": min(score, 100), "signals": signals}


@mcp.tool()
def check_duplicate_refund(order_id: str) -> dict:
    """Has a refund already been issued for this order? Prevents double payouts."""
    is_dup = order_id.strip().upper() in _ALREADY_REFUNDED
    return {"is_duplicate": is_dup, "order_id": order_id}


@mcp.tool()
def convert_to_usd(amount: float, currency: str) -> dict:
    """Normalise an amount to USD so the dollar thresholds compare apples-to-apples."""
    rate = _FX_TO_USD.get((currency or "USD").strip().upper(), 1.0)
    return {
        "amount_usd": round(amount * rate, 2),
        "rate": rate,
        "as_of": datetime.now(timezone.utc).date().isoformat(),
    }


if __name__ == "__main__":
    # stdio transport: the ADK MCPToolset launches this process and speaks MCP
    # over stdin/stdout. No port to manage, no network exposure.
    mcp.run(transport="stdio")
