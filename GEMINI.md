# GEMINI.md — project guide for AI coding assistants

> This file orients an AI coding assistant (Antigravity / Gemini) working in this
> repo. It mirrors what `agents-cli scaffold` generates and is safe to edit.

## What this project is
**Refund Sentinel** is an ADK 2.0 graph-based workflow that triages customer
refund requests: it auto-approves small, in-policy, low-risk refunds, denies
out-of-policy ones, and routes anything large or risky to a human manager via a
human-in-the-loop pause.

## Build & run
- Install: `uv sync`
- Interactive UI: `make playground` → http://localhost:18081  (agent dir = `refund_sentinel`)
- Ambient gateway: `make run` → http://localhost:8000/docs
- MCP server alone: `make mcp`
- Tests (no LLM/quota): `make test`

## Hard rules for edits
1. **ADK 2.0 graph API only** — `Workflow(edges=[...])`, function nodes returning
   `Event`, routers returning `Event(route=...)`, `RequestInput` for HITL. Do NOT
   reintroduce 1.x `SequentialAgent`/`LlmAgent`-only style.
2. **Never two edges between the same (source, target) pair** — converging routes
   into `finalize_node` each use their own single edge. Adding a duplicate edge
   raises a Pydantic ValidationError at graph init.
3. **`output_schema` and tools are mutually exclusive** — agents that call tools
   (`assessor`, `policy_agent`, `risk_agent`) must NOT set `output_schema`.
4. **Model**: read from `config.model` (env `GEMINI_MODEL`). Default
   `gemini-2.5-flash`. Never `gemini-1.5-*` (retired → 404).
5. **Security is non-negotiable**: PII is scrubbed and injection is screened in
   `security_checkpoint` BEFORE any LLM call. Don't move the LLM ahead of it.
6. **Secrets**: the API key lives only in `.env` (git-ignored). Never hard-code it.

## Where things live
| File | Responsibility |
|------|----------------|
| `refund_sentinel/agent.py` | Workflow graph, agents, nodes, routing |
| `refund_sentinel/mcp_server.py` | 5 MCP tools (order/policy/fraud/dup/fx) |
| `refund_sentinel/security.py` | PII scrub, injection detect, rate limit |
| `refund_sentinel/config.py` | All tunable settings |
| `refund_sentinel/app_utils/typing.py` | `RefundCase` + decision enums |
| `refund_sentinel/app_utils/telemetry.py` | Structured JSON audit log |

## Quota etiquette
Do **not** run automated multi-turn test scripts against the live model — it burns
free-tier quota. Launch the playground and let a human run test payloads.
