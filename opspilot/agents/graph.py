"""LangGraph StateGraph builder and runner for OpsPilot investigations."""

import logging
from typing import Any

from opspilot.agents.nodes import (
    database_diagnostic_node,
    historical_incident_node,
    incident_understanding_node,
    knowledge_retrieval_node,
    log_analysis_node,
    monitoring_node,
    orchestrator_node,
    remediation_planning_node,
    root_cause_analysis_node,
)
from opspilot.agents.state import InvestigationState, MAX_INVESTIGATION_STEPS

logger = logging.getLogger(__name__)


def _route_after_orchestrator(state: InvestigationState) -> str:
    return "end" if state.get("short_circuit") else "log_analysis"


def _route_after_monitoring(state: InvestigationState) -> str:
    return "end" if state.get("short_circuit") else "database_diagnostic"


def build_investigation_graph():
    """Compile the LangGraph StateGraph when langgraph is installed."""
    from langgraph.graph import END, StateGraph

    workflow = StateGraph(InvestigationState)
    workflow.add_node("incident_understanding", incident_understanding_node)
    workflow.add_node("orchestrator", orchestrator_node)
    workflow.add_node("log_analysis", log_analysis_node)
    workflow.add_node("monitoring", monitoring_node)
    workflow.add_node("database_diagnostic", database_diagnostic_node)
    workflow.add_node("knowledge_retrieval", knowledge_retrieval_node)
    workflow.add_node("historical_incident", historical_incident_node)
    workflow.add_node("root_cause_analysis", root_cause_analysis_node)
    workflow.add_node("remediation_planning", remediation_planning_node)

    workflow.set_entry_point("incident_understanding")
    workflow.add_edge("incident_understanding", "orchestrator")
    workflow.add_conditional_edges(
        "orchestrator",
        _route_after_orchestrator,
        {"end": END, "log_analysis": "log_analysis"},
    )
    workflow.add_edge("log_analysis", "monitoring")
    workflow.add_conditional_edges(
        "monitoring",
        _route_after_monitoring,
        {"end": END, "database_diagnostic": "database_diagnostic"},
    )
    workflow.add_edge("database_diagnostic", "knowledge_retrieval")
    workflow.add_edge("knowledge_retrieval", "historical_incident")
    workflow.add_edge("historical_incident", "root_cause_analysis")
    workflow.add_edge("root_cause_analysis", "remediation_planning")
    workflow.add_edge("remediation_planning", END)
    return workflow.compile()


def run_investigation_graph(
    title: str,
    description: str,
    llm_client: Any = None,
    max_steps: int = MAX_INVESTIGATION_STEPS,
    precollected_bundle: dict[str, dict[str, Any]] | None = None,
    precollected_valid_ids: list[str] | None = None,
    precollected_db_sessions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run the Phase 5 LangGraph investigation and return the API-compatible result dict."""
    initial_state: InvestigationState = {
        "title": title,
        "description": description,
        "llm_client": llm_client,
        "step_count": 0,
        "max_steps": max_steps,
        "evidence_bundle": dict(precollected_bundle or {}),
        "valid_evidence_ids": list(precollected_valid_ids or []),
        "db_sessions": list(precollected_db_sessions or []),
        "audit_events": [],
        "short_circuit": False,
    }

    graph = build_investigation_graph()
    final_state = graph.invoke(initial_state)

    return {
        "status": final_state.get("status", "INSUFFICIENT_EVIDENCE"),
        "root_cause": final_state.get("root_cause", ""),
        "confidence": final_state.get("confidence", "LOW"),
        "cited_evidence_ids": final_state.get("cited_evidence_ids", []),
        "recommended_action": final_state.get("recommended_action", "requires_human_review"),
        "summary": final_state.get("summary", ""),
        "pre_sessions": final_state.get("db_sessions", []),
        "valid_evidence_ids": final_state.get("valid_evidence_ids", []),
        "alternatives": final_state.get("alternatives", []),
        "missing_evidence": final_state.get("missing_evidence", []),
        "investigation_plan": final_state.get("investigation_plan", []),
        "remediation_plan": final_state.get("remediation_plan", {}),
        "agent_audit": final_state.get("audit_events", []),
    }
