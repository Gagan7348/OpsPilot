"""Shared state contract for the OpsPilot LangGraph investigation workflow."""

from typing import Any, TypedDict

MAX_INVESTIGATION_STEPS = 12
ALLOWED_ACTIONS = {"recycle_payment_pool", "none", "requires_human_review"}


class InvestigationState(TypedDict, total=False):
    """Mutable state passed across LangGraph agent nodes."""

    # Input incident
    title: str
    description: str

    # Structured context from Incident Understanding Agent
    incident_context: dict[str, Any]

    # Plan & execution control from Orchestrator Agent
    investigation_plan: list[str]
    step_count: int
    max_steps: int
    llm_client: Any

    # Evidence collected by deterministic Phase 3 tools
    evidence_bundle: dict[str, dict[str, Any]]
    valid_evidence_ids: list[str]
    db_sessions: list[dict[str, Any]]

    # Specialized agent findings
    log_findings: dict[str, Any]
    monitoring_findings: dict[str, Any]
    db_findings: dict[str, Any]
    knowledge_findings: dict[str, Any]
    historical_findings: dict[str, Any]

    # Early exit flag (e.g. healthy system with 0 errors)
    short_circuit: bool

    # Root Cause Analysis Agent output
    status: str
    root_cause: str
    confidence: str
    cited_evidence_ids: list[str]
    alternatives: list[str]
    missing_evidence: list[str]
    summary: str

    # Remediation Planning Agent output (never executes directly)
    recommended_action: str
    remediation_plan: dict[str, Any]

    # Deterministic audit trail
    audit_events: list[dict[str, Any]]
