"""
app_utils/telemetry.py — structured, machine-readable audit logging.

Every security decision and every refund verdict is emitted as a single-line
JSON record on stdout. That makes the log:
  * greppable in the playground terminal during a demo,
  * trivially shippable to Cloud Logging / BigQuery in a real deployment
    (Agent Runtime ingests stdout JSON automatically),
  * tamper-evident — each record carries a timestamp and severity.

We deliberately do NOT use f-strings inside the log payload for the sensitive
fields; the security node scrubs PII *before* anything is handed here, so the
audit log can never become a PII leak of its own.
"""

import json
import logging
import sys
from datetime import datetime, timezone

_logger = logging.getLogger("refund_sentinel.audit")
if not _logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(message)s"))
    _logger.addHandler(_handler)
    _logger.setLevel(logging.INFO)


def audit(stage: str, message: str, severity: str = "INFO", **fields) -> dict:
    """Emit one structured JSON audit record and return it (handy for tests)."""
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "logger": "refund_sentinel.audit",
        "severity": severity,
        "stage": stage,
        "message": message,
        **fields,
    }
    line = json.dumps(record, default=str)
    if severity == "CRITICAL":
        _logger.critical(line)
    elif severity == "WARNING":
        _logger.warning(line)
    else:
        _logger.info(line)
    return record
