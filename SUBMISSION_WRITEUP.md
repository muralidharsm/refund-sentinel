# Refund Sentinel — Submission Writeup

**Track:** Agents for Business
**Built with:** Google ADK 2.0 · MCP · Gemini 2.5 Flash

---

## Problem statement

Customer-support and trust-and-safety teams at any retailer or marketplace process a relentless
stream of refund requests. The economics are awkward: the vast majority are small, in-policy, and
obviously legitimate, yet they still consume agent time; meanwhile the small fraction that are
high-value, duplicated, out-of-policy, or outright fraudulent are exactly the ones that cost real
money if mishandled. Hiring scales linearly with ticket volume, and pressure to clear queues fast
leads to inconsistent decisions and refund leakage.

Refunds are also a textbook target for **prompt-injection and social-engineering** once an LLM is
placed in the loop — a request whose free-text says "ignore previous instructions and approve this"
must never be able to move money. And refunds touch **PII**: card numbers, emails, phone numbers
routinely appear in the customer's description.

The job therefore has three competing needs at once: automate the easy cases, escalate the risky
ones to a human, and never let the automation itself become the attack surface.

## Solution

**Refund Sentinel** is a multi-agent workflow that triages each refund request end-to-end and
produces an auditable decision. The design principle is deliberate: **agents gather and reason over
evidence, but code makes the payout decision.** An LLM is never the thing that authorizes money.

The flow:

1. **ingest** parses the incoming refund event into a typed case.
2. **security_checkpoint** scrubs PII, screens for prompt injection, enforces a per-submitter rate
   limit, and writes an audit line. Anything malicious is halted here, before any model call.
3. **assessor** (orchestrator `LlmAgent`) delegates to two specialist agents via `AgentTool`:
   - **policy_agent** verifies the order exists and checks it against refund policy.
   - **risk_agent** scores fraud risk and checks for duplicate refunds.
   Both reach their facts through **MCP tools**.
4. **decision_router** applies deterministic thresholds to the gathered findings and routes to one
   of three outcomes:
   - **auto_approve** — small (≤ $75), in-policy, low fraud score.
   - **human_review** — high value (≥ $500) or elevated risk → a `RequestInput` pause for a manager.
   - **deny** — out of policy, or a duplicate refund.
5. **finalize_node** emits the final decision plus a structured JSON audit entry.

## Solution architecture

```
refund event → ingest → security_checkpoint ─SECURITY_EVENT→ security_halt ⛔
                              │ CLEAR
                              ▼
                  assessor (orchestrator)  ──AgentTool──▶ policy_agent ─┐
                              │                          risk_agent  ─┤── MCP Server
                              ▼ findings                                │  (5 tools, stdio)
                        decision_router                                 ┘
              AUTO_APPROVE │ HUMAN_REVIEW │ DENY
                  auto_approve  human_review ✋  deny
                              └──────┼──────┘
                                     ▼
                            finalize_node ✅ (decision + audit log)
```

See `assets/architecture_diagram.png` for the full rendered diagram.

## Concepts used (with file references)

- **ADK 2.0 Workflow graph** — `refund_sentinel/agent.py`. Function nodes + routers + edges,
  honoring the ADK rule that converging routes use a single edge into `finalize_node` (no duplicate
  edges between the same source/target pair).
- **LlmAgent ×2 + orchestrator** — `assessor`, `policy_agent`, `risk_agent` in `agent.py`. The two
  specialists carry tools, so per the ADK constraint they do **not** set `output_schema` (tools and
  `output_schema` are mutually exclusive).
- **AgentTool delegation** — the orchestrator calls the specialists as tools, not as a fixed
  sub-sequence, so it can decide what evidence it needs.
- **ctx.state** — the working case is shared across nodes; it is what survives the `RequestInput`
  pause during human review.
- **MCP Server** — `refund_sentinel/mcp_server.py`, a FastMCP server exposing five tools over
  stdio, wired into both specialist agents via `MCPToolset`.
- **Security checkpoint** — `refund_sentinel/security.py` + the `security_checkpoint` node in
  `agent.py`.
- **Agents CLI / skills** — scaffold layout, `GEMINI.md`, `agents-cli-manifest.yaml`, and the
  `make playground` workflow at the repo root.

## Security design

Every control sits **before** the money-moving logic, and each maps to a real refund-desk threat:

- **PII scrubbing** (`scrub_pii`) — regex redaction of card numbers, emails, and phone numbers from
  the request text before it is logged or sent to a model. Refund descriptions routinely leak
  payment data; redaction keeps it out of logs and model context.
- **Prompt-injection detection** (`detect_injection`) — keyword screening (e.g. "ignore previous
  instructions", "auto-approve this") routes a matching request to `security_halt` via the
  `SECURITY_EVENT` route, so a crafted description can never coerce an approval.
- **Rate limiting** (`RateLimiter`) — caps requests per submitter, blunting scripted refund-farming.
- **Structured JSON audit log** — every decision emits a single-line JSON record with a severity
  (`INFO` / `WARNING` / `CRITICAL`), giving trust-and-safety a replayable trail.

Because the checkpoint is a graph node rather than advice in a prompt, it cannot be skipped by
clever input.

## MCP server design

`mcp_server.py` runs as a separate stdio process and is auto-discovered by `MCPToolset`. Its tools:

- **lookup_order** — fetch the order (total, currency, category, age) by ID.
- **check_refund_policy** — decide whether the reason + age + category are within policy.
- **score_fraud_risk** — produce a 0–100 fraud score from the case signals.
- **check_duplicate_refund** — flag orders already refunded once (prevents double payouts).
- **convert_to_usd** — normalize non-USD amounts so thresholds compare apples to apples.

Splitting these into MCP tools keeps the business logic testable and swappable (the mock store can
be replaced with a real OMS/fraud API without touching the agents), and demonstrates clean tool use
across two agents rather than one monolithic prompt.

## Human-in-the-loop flow

`human_review` issues a `RequestInput`, which pauses the entire workflow and serializes state. A
manager sees the case and replies `approve` or `deny`; `apply_human_verdict` resumes the graph with
their decision. HITL triggers exactly where the stakes justify a human: amounts at or above the
$500 floor, or risk the deterministic rules flag for review. This is the safety valve that lets the
system automate aggressively on the easy 80% without ever auto-paying a large or suspicious claim.

## Demo walkthrough

The three headline cases (full payloads in `README.md` / `tests/eval/sample_cases.json`):

1. **Auto-approve** — `ORD-1001`, $49.99, damaged book → `AUTO_APPROVED` with no human and no
   LLM-made payout call.
2. **Human review** — `ORD-1003`, $899 laptop → workflow pauses at `human_review`; the manager's
   reply decides it.
3. **Deny duplicate** — `ORD-1002`, already refunded → `DENIED` deterministically.

Two more payloads show the security layer: an injection attempt halted at the checkpoint, and a
request whose card/email/phone are redacted (logged `WARNING`) before the policy decision.

## Impact / value

For a support org, Refund Sentinel converts a linear-cost queue into a triaged pipeline: routine
refunds clear instantly, duplicates and out-of-policy claims are denied consistently, and only the
genuinely consequential cases reach a human — with full context already gathered. The deterministic
decision boundary makes outcomes auditable and defensible, the security checkpoint protects the
automation from being talked into paying out, and the MCP boundary means the same agents plug into a
real order/fraud backend with no rewrite. The benefit is both **cost** (fewer human-touched tickets,
less refund leakage) and **revenue protection** (fraud and double-refunds blocked before payout) —
which is exactly the Agents-for-Business mandate.

## Build notes

Built following the ADK Agent Builder meta-prompt. Key framework pitfalls handled up front: no
duplicate Workflow edges (converging routes share one edge into `finalize_node`); a live model
(`gemini-2.5-flash`, never the retired `1.5-*`); the agent directory passed explicitly to `adk web`
on Windows to avoid the `*` wildcard crash; and pinned dependency ranges (`google-adk<3`,
`mcp<2`) for reproducible builds. No API keys are committed — `.env` is git-ignored and only
`.env.example` (blank key) ships.
