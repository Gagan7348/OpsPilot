"""Structured JSON logging with secret redaction."""

import json
import logging
import os
import sys
from datetime import datetime, timezone


class SecretRedactingFilter(logging.Filter):
    """Redact sensitive environment values from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        secrets = [
            os.getenv("GROQ_API_KEY", ""),
            os.getenv("REMEDIATION_ADMIN_TOKEN", ""),
        ]
        for pair in os.getenv("APPROVER_TOKENS", "").split(","):
            tok = pair.split(":", 1)[0].strip()
            if tok:
                secrets.append(tok)

        for secret in secrets:
            if not secret:
                continue
            if isinstance(record.msg, str) and secret in record.msg:
                record.msg = record.msg.replace(secret, "[REDACTED]")
            if record.args:
                record.args = tuple(
                    arg.replace(secret, "[REDACTED]") if isinstance(arg, str) else arg
                    for arg in record.args
                )
        return True


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with structured JSON output and secret redaction."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(SecretRedactingFilter())

    root.handlers.clear()
    root.addHandler(handler)
