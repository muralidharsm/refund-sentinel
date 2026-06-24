# 🛡️ Refund Sentinel

**Autonomous customer-refund triage, approval & fraud defense — built on Google ADK 2.0.**
*AI Agents Intensive Capstone · Track: Agents for Business*

Refund Sentinel is a multi-agent system that reads an incoming refund request, checks it
against order records and refund policy, scores it for fraud, and then makes a **deterministic,
auditable decision**: auto-approve small in-policy refunds, deny out-of-policy or duplicate
ones, and pause for a human manager on anything high-value or risky. Every decision is gated
by a security checkpoint and written to a structured JSON audit log.

---

## Why agents?

Refund desks drown in repetitive low-value tickets while the genuinely risky ones — large
payouts, duplicate claims, social-engineering attempts — need careful human judgment. A single
LLM prompt can't be trusted to move money. Refund Sentinel splits the work: **specialized
LlmAgents** gather and reason over evidence (order lookup, policy, fraud, duplicates) through
**MCP tools**, while the **payout decision itself is deterministic code** with fixed thresholds.
Humans stay in the loop exactly where the stakes justify it. The result is fast automation for
the 80% of easy cases and a safe, logged escalation path for the rest.

---

## Prerequisites

- **Python 3.11+** — <https://www.python.org/downloads/>
- **uv** (package manager) — <https://docs.astral.sh/uv/>
- **A Gemini API key** — <https://aistudio.google.com/apikey>

---

## Quick start

```bash
git clone <your-repo-url>
cd refund-sentinel
cp .env.example .env          # then paste your GOOGLE_API_KEY into .env
make install                  # uv sync — installs ADK, MCP SDK, FastAPI

# macOS / Linux
make playground               # opens the ADK Dev UI at http://localhost:18081

# Windows (PowerShell) — pass the agent dir explicitly to avoid the '*' wildcard crash
uv run adk web refund_sentinel --host 127.0.0.1 --port 18081 --reload_agents
```

> Open <http://localhost:18081>, pick the **refund_sentinel** agent, and paste one of the
> sample JSON payloads below into the chat box.

---

## Architecture

![Architecture diagram](assets/architecture_diagram.png)

```
                          ┌──────────────────────┐
  refund event ─▶ ingest ─▶  security_checkpoint  ├──SECURITY_EVENT──▶ security_halt ⛔
                          └──────────┬───────────┘   (PII · injection · rate limit)
                                     │ CLEAR
                                     ▼
                        ┌────────────────────────┐        ┌──────── MCP Server ────────┐
                        │  assessor (orchestrator)│        │ lookup_order               │
                        └──────────┬─────────────┘        │ check_refund_policy        │
                            AgentTool delegation           │ score_fraud_risk           │
                     ┌───────────────┴────────────┐        │ check_duplicate_refund     │
                     ▼                             ▼        │ convert_to_usd             │
              policy_agent ◀───── MCP ────▶ risk_agent ◀────┤ (stdio, MCPToolset)        │
                     └───────────────┬────────────┘        └────────────────────────────┘
                                     │ findings
                                     ▼
                          ┌──────────────────────┐
                          │    decision_router     │  deterministic thresholds
                          └───┬────────┬───────┬───┘
                 AUTO_APPROVE │   HUMAN_REVIEW  │ DENY
                              ▼        ▼        ▼
                     auto_approve  human_review✋  deny
                              └────────┼────────┘
                                       ▼
                              finalize_node ✅  (decision + JSON audit log)
```

- **assessor** — orchestrator `LlmAgent`; delegates to the two specialists via `AgentTool`.
- **policy_agent** — `LlmAgent` with MCP tools; verifies the order and checks refund policy.
- **risk_agent** — `LlmAgent` with MCP tools; scores fraud risk and detects duplicate refunds.
- **security_checkpoint** — function node: PII scrub, prompt-injection detection, rate limit, audit.
- **decision_router** — function node: deterministic thresholds map findings → one of three routes.
- **human_review** — function node: `RequestInput` pauses the workflow for a manager's verdict.
- **finalize_node** — single terminal node; emits the decision and the structured audit entry.

---

## How to run

| Command | What it does |
|---------|--------------|
| `make install` | Install dependencies with `uv sync` |
| `make playground` | Interactive ADK Dev UI at <http://localhost:18081> |
| `make run` | Run the FastAPI ambient gateway (event-driven mode) |
| `make mcp` | Launch the MCP tool server on its own (debugging) |
| `make test` | Run the offline unit tests (no LLM calls, no quota used) |
| `make lint` | Ruff lint |

> **Quota note:** the agents use `gemini-2.5-flash` by default. If you hit free-tier limits,
> set `GEMINI_MODEL=gemini-2.5-flash-lite` in `.env`. The `gemini-1.5-*` models are retired
> and return 404 — do not use them.

---

## Sample test cases

Paste any one object's JSON (from `tests/eval/sample_cases.json`) into the playground.

### 1) Auto-approve — small, in-policy, low risk
```json
{"request_id":"req-AUTO-1","order_id":"ORD-1001","submitter":"agent.sam@store.com",
 "customer_email":"buyer1@example.com","amount":49.99,"currency":"USD",
 "reason_code":"DAMAGED","description":"Book arrived with a torn cover.","days_since_purchase":8}
```
- **Expected:** `AUTO_APPROVED`. Order verified, within the damaged-item window, low fraud
  score, under the **$75** ceiling. No human, no LLM-made payout decision.
- **Check:** terminal shows an `INFO` audit line with `decision: AUTO_APPROVED`.

### 2) Human review — high value forces escalation
```json
{"request_id":"req-REVIEW-1","order_id":"ORD-1003","submitter":"agent.sam@store.com",
 "customer_email":"buyer2@example.com","amount":899.00,"currency":"USD",
 "reason_code":"NOT_AS_DESCRIBED","description":"Laptop specs differ from the listing.","days_since_purchase":3}
```
- **Expected:** `NEEDS_REVIEW` → the workflow **pauses** at `human_review` via `RequestInput`
  because the amount is over the **$500** floor. Reply `approve` or `deny` in the UI to resume.
- **Check:** the UI prompts you for a manager verdict; the final decision reflects your reply.

### 3) Deny — duplicate refund
```json
{"request_id":"req-DENY-1","order_id":"ORD-1002","submitter":"agent.sam@store.com",
 "customer_email":"buyer3@example.com","amount":320.00,"currency":"USD",
 "reason_code":"DEFECTIVE","description":"Wants a second refund on the same order.","days_since_purchase":12}
```
- **Expected:** `DENIED`. `check_duplicate_refund` flags `ORD-1002` as already refunded; the
  deterministic router refuses to pay twice — no human needed.
- **Check:** audit line shows `decision: DENIED`, reason references the duplicate.

> A fourth payload (`case_4_security_injection`) and a fifth (`case_5_pii_redaction`) in
> `sample_cases.json` exercise the security checkpoint: the injection attempt is halted before
> any LLM call, and card/email/phone PII is redacted and logged with a `WARNING`.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `404` / `model not found` on first query | Using a retired `gemini-1.5-*` model | Set `GEMINI_MODEL=gemini-2.5-flash` in `.env` |
| `Got unexpected extra arguments` on Windows | Shell expanded the `*` in `--allow_origins` | Run `uv run adk web refund_sentinel --host 127.0.0.1 --port 18081 --reload_agents` directly |
| `no agents found` | Wrong agent directory passed to `adk web` | The agent dir is **`refund_sentinel`** (it contains `agent.py`) |
| `429 RESOURCE_EXHAUSTED` | Free-tier quota hit | Switch to `gemini-2.5-flash-lite`, or use a fresh-account API key |
| Code edits don't take effect (Windows) | `adk web` hot-reload is unreliable on Windows | Stop the server fully and relaunch after every code edit |

---

## Assets

| Cover banner | Architecture |
|---|---|
| ![Cover](assets/cover_page_banner.png) | ![Diagram](assets/architecture_diagram.png) |

Kaggle card/thumbnail (560×280): `assets/card_thumbnail_560x280.png`

---

## Demo Script

A timed, spoken narration for the ≤5-minute demo video lives in [`DEMO_SCRIPT.txt`](DEMO_SCRIPT.txt).

---

## Push to GitHub

1. Create a new repo at <https://github.com/new>
   - Name: `refund-sentinel`
   - Visibility: **Public** (required so judges can view it)
   - Do **NOT** initialize with a README (you already have one)

2. In your terminal:
   ```bash
   cd refund-sentinel
   git init
   git add .
   git commit -m "Initial commit: Refund Sentinel ADK agent"
   git branch -M main
   git remote add origin https://github.com/<your-username>/refund-sentinel.git
   git push -u origin main
   ```

3. Confirm `.gitignore` keeps these out of the repo:
   ```
   .env          ← your API key — must NEVER be pushed
   .venv/
   __pycache__/
   *.pyc
   .adk/
   ```

> ⚠️ **NEVER push `.env` to GitHub.** Your Gemini API key would be exposed publicly.
> `.env.example` (with a blank key) is the one that gets committed.

---

## Concepts demonstrated (capstone rubric)

- **Multi-agent system (ADK)** — `Workflow` graph + orchestrator + 2 `LlmAgent` specialists + `AgentTool` + `ctx.state` — `refund_sentinel/agent.py`
- **MCP Server** — 5 stdio tools wired into 2 agents via `MCPToolset` — `refund_sentinel/mcp_server.py`
- **Security** — `security_checkpoint` node: PII scrub + injection detection + rate limit + JSON audit log — `refund_sentinel/security.py`, `refund_sentinel/agent.py`
- **Agent skills / Agents CLI** — scaffold layout, `GEMINI.md`, `make playground` — repo root

See [`SUBMISSION_WRITEUP.md`](SUBMISSION_WRITEUP.md) for the full project report.
