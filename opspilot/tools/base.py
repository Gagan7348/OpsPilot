"""Shared structured result contract for diagnostic tools."""

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4
from pydantic import BaseModel, Field


class ToolResult(BaseModel):
    """Structured, validated output from any diagnostic tool."""

    tool_name: str
    status: Literal["ok", "error", "timeout"]
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    source: str
    evidence_id: str = Field(default_factory=lambda: f"ev-{uuid4().hex[:12]}")
    data: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
