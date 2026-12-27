"""Deterministic audit trail helper for agent workflow execution."""

from datetime import datetime, timezone
from typing import Any


def record_agent_event(
    state: dict[str, Any],
    agent: str,
    event_type: str,
    details: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Append a timestamped audit entry without using an LLM."""
    events = list(state.get("audit_events", []))
    events.append(
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "agent": agent,
            "event_type": event_type,
            "details": details or {},
        }
    )
    return events


def increment_step(state: dict[str, Any]) -> int:
    """Increment the deterministic investigation step counter."""
    return int(state.get("step_count", 0)) + 1
