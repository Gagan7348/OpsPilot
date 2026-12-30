"""Read-only log collection and error analysis tools."""

from collections import Counter
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re

from opspilot.tools.base import ToolResult

MAX_LINE_LENGTH = 1000
MAX_TOTAL_BYTES = 64 * 1024
_SECRET_PATTERN = re.compile(
    r"(gsk_[A-Za-z0-9_\-]+|password\s*=\s*\S+|token\s*=\s*\S+)",
    re.IGNORECASE,
)


def _sanitize_text(text: str) -> str:
    """Mask potential secrets and cap line length."""
    masked = _SECRET_PATTERN.sub("[REDACTED]", text)
    if len(masked) > MAX_LINE_LENGTH:
        return masked[:MAX_LINE_LENGTH] + "...[truncated]"
    return masked


def _read_log_entries(log_path: str, limit: int) -> tuple[list[dict], int]:
    """Read newest JSON log lines from active and rotated log files within MAX_TOTAL_BYTES."""
    path = Path(log_path)
    if not path.exists():
        raise FileNotFoundError(f"Log file not found: {log_path}")

    # Active file is newest, followed by rotated backups (.1, .2, ...)
    files = [path] + sorted(path.parent.glob(f"{path.name}.*"))
    entries: list[dict] = []
    skipped = 0
    total_bytes = 0

    for file_path in files:
        if not file_path.is_file():
            continue
        with file_path.open("r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        for raw_line in reversed(lines):
            line = raw_line.strip()
            if not line:
                continue
            if total_bytes + len(line) > MAX_TOTAL_BYTES:
                break
            try:
                parsed = json.loads(line)
                if not isinstance(parsed, dict):
                    skipped += 1
                    continue
                msg = _sanitize_text(str(parsed.get("message", "")))
                entries.append(
                    {
                        "timestamp": str(parsed.get("timestamp", "")),
                        "level": str(parsed.get("level", "INFO")),
                        "logger": str(parsed.get("logger", "")),
                        "message": msg,
                    }
                )
                total_bytes += len(msg)
            except json.JSONDecodeError:
                skipped += 1
        if total_bytes >= MAX_TOTAL_BYTES or len(entries) >= limit:
            break

    entries.reverse()
    return entries[-limit:], skipped


def _filter_since(entries: list[dict], since_minutes: int | None) -> list[dict]:
    if since_minutes is None:
        return entries
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=since_minutes)
    filtered = []
    for e in entries:
        ts_raw = e.get("timestamp", "")
        try:
            ts = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts >= cutoff:
                filtered.append(e)
        except ValueError:
            continue
    return filtered


def collect_logs(
    limit: int = 50,
    level: str | None = None,
    since_minutes: int | None = 5,
    log_path: str | None = None,
) -> ToolResult:
    """Collect recent structured log entries from the shared read-only log volume."""
    target_path = log_path or os.getenv("PAYMENT_LOG_PATH", "/var/log/payment-service/app.log")
    bounded_limit = max(1, min(limit, 200))
    try:
        entries, skipped = _read_log_entries(target_path, bounded_limit)
        entries = _filter_since(entries, since_minutes)
        if level:
            entries = [e for e in entries if e["level"].upper() == level.upper()]
        if not entries:
            return ToolResult(
                tool_name="collect_logs",
                status="error",
                source=target_path,
                data={"count": 0, "skipped_malformed": skipped},
                error="No matching log entries found",
            )
        return ToolResult(
            tool_name="collect_logs",
            status="ok",
            source=target_path,
            data={"count": len(entries), "skipped_malformed": skipped, "logs": entries},
        )
    except Exception as exc:
        return ToolResult(
            tool_name="collect_logs",
            status="error",
            source=target_path,
            error=str(exc),
        )


def analyze_log_errors(
    limit: int = 100,
    since_minutes: int | None = 5,
    log_path: str | None = None,
) -> ToolResult:
    """Group ERROR logs by message pattern and return frequency + timestamps."""
    target_path = log_path or os.getenv("PAYMENT_LOG_PATH", "/var/log/payment-service/app.log")
    bounded_limit = max(1, min(limit, 500))
    try:
        entries, skipped = _read_log_entries(target_path, bounded_limit)
        entries = _filter_since(entries, since_minutes)
        errors = [e for e in entries if e["level"].upper() == "ERROR"]
        counts = Counter(e["message"] for e in errors)
        grouped = [
            {"message": msg, "count": cnt}
            for msg, cnt in counts.most_common(20)
        ]
        return ToolResult(
            tool_name="analyze_log_errors",
            status="ok",
            source=target_path,
            data={
                "total_errors": len(errors),
                "skipped_malformed": skipped,
                "error_groups": grouped,
            },
        )
    except Exception as exc:
        return ToolResult(
            tool_name="analyze_log_errors",
            status="error",
            source=target_path,
            error=str(exc),
        )
