"""Investigation service delegating to the Phase 5 LangGraph multi-agent workflow."""

from typing import Any

from opspilot.agents.graph import run_investigation_graph
from opspilot.tools.database import check_db_diagnostics
from opspilot.tools.health import check_service_health
from opspilot.tools.logs import analyze_log_errors, collect_logs
from opspilot.tools.metrics import query_prometheus_metrics


def _collect_evidence() -> tuple[dict[str, Any], set[str], list[dict[str, Any]]]:
    """Run deterministic Phase 3 tools and return summarized evidence, valid IDs, and DB sessions."""
    tools_output = [
        check_service_health("payment-service"),
        analyze_log_errors(limit=50),
        collect_logs(limit=15, level="ERROR"),
        query_prometheus_metrics("payment_db_pool_checked_out"),
        query_prometheus_metrics("payment_5xx_total"),
        check_db_diagnostics(),
    ]
    valid_ids = {t.evidence_id for t in tools_output}
    db_sessions = tools_output[-1].data.get("sessions", []) if tools_output[-1].status == "ok" else []

    bundle = {
        t.tool_name: {
            "evidence_id": t.evidence_id,
            "status": t.status,
            "data": t.data,
            "error": t.error,
        }
        for t in tools_output
    }
    return bundle, valid_ids, db_sessions


def investigate_incident(title: str, description: str, llm_client: Any = None) -> dict[str, Any]:
    """Collect evidence and run the modular multi-agent investigation workflow."""
    bundle, valid_ids, db_sessions = _collect_evidence()
    return run_investigation_graph(
        title=title,
        description=description,
        llm_client=llm_client,
        precollected_bundle=bundle,
        precollected_valid_ids=sorted(valid_ids),
        precollected_db_sessions=db_sessions,
    )
