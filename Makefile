# Refund Sentinel — developer commands.
# The agent source directory is `refund_sentinel` (NOT `app`). The playground
# target points adk web directly at it to avoid the `*` wildcard crash on Windows.

AGENT_DIR := refund_sentinel
PORT := 18081

.PHONY: install playground run test lint mcp clean

install:           ## Install all dependencies into a local venv
	uv sync

playground:        ## Launch the interactive ADK Dev UI at http://localhost:18081
	uv run adk web $(AGENT_DIR) --host 127.0.0.1 --port $(PORT) --reload_agents

run:               ## Run the ambient FastAPI gateway at http://localhost:8000
	uv run uvicorn refund_sentinel.fast_api_app:app --reload --port 8000

mcp:               ## Run the MCP tool server standalone (for inspecting tool calls)
	uv run python -m refund_sentinel.mcp_server

test:              ## Run the unit tests (no LLM calls, no quota used)
	uv run pytest

lint:              ## Static checks
	uv run ruff check refund_sentinel

clean:             ## Remove caches and local ADK state
	rm -rf .pytest_cache .ruff_cache **/__pycache__ .adk *.db artifacts
