# Refund Sentinel — container image for Agent Runtime / Cloud Run.
# Deployment is OPTIONAL for judging; this is here so the project is reproducibly
# deployable. The MCP server runs in-process as a stdio child of the agent, so a
# single image is all that's needed.

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install uv for fast, reproducible installs from the locked dependency set.
RUN pip install --no-cache-dir uv

# Copy dependency manifests first for better layer caching.
COPY pyproject.toml ./
COPY refund_sentinel ./refund_sentinel

RUN uv pip install --system ".[gcp]" 2>/dev/null || uv pip install --system .

# Cloud Run / Agent Runtime injects $PORT; default to 8080 locally.
ENV PORT=8080
EXPOSE 8080

# Serve the ambient gateway. (For the interactive Dev UI use `adk web` locally.)
CMD ["sh", "-c", "uvicorn refund_sentinel.fast_api_app:app --host 0.0.0.0 --port ${PORT}"]
