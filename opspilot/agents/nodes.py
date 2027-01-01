"""Specialized LangGraph agent nodes for OpsPilot Phase 5."""

import json
import logging
from typing import Any

from opspilot.agents.audit import increment_step, record_agent_event
from opspilot.agents.state import ALLOWED_ACTIONS, InvestigationState, MAX_INVESTIGATION_STEPS
from opspilot.core.config import get_settings
from opspilot.knowledge.store import get_knowledge_base
from opspilot.llm.groq_client import get_groq_client
from opspilot.tools.database import check_db_diagnostics
from opspilot.tools.health import check_service_health
from opspilot.tools.incidents import get_recent_incidents
from opspilot.tools.logs import analyze_log_errors, collect_logs
from opspilot.tools.metrics import query_prometheus_metrics

logger = logging.getLogger(__name__)


def _merge_evidence(
    state: InvestigationState,
    tools_output: list[Any],
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    bundle = dict(state.get("evidence_bundle", {}))
    valid_ids = set(state.get("valid_evidence_ids", []))
    for tool_result in tools_output:
        bundle[tool_result.tool_name] = {
            "evidence_id": tool_result.evidence_id,
            "status": tool_result.status,
            "data": tool_result.data,
            "error": tool_result.error,
        }
        valid_ids.add(tool_result.evidence_id)
    return bundle, sorted(valid_ids)


def incident_understanding_node(state: InvestigationState) -> dict[str, Any]:
    """Extract structured context from the natural-language incident."""
    title = state.get("title", "")
    description = state.get("description", "")
    combined = f"{title} {description}".lower()

    affected_systems: list[str] = []
    if "payment" in combined:
        affected_systems.append("payment-service")
    if any(k in combined for k in ("db", "database", "postgres", "pool", "connection")):
        affected_systems.append("postgres")
    if not affected_systems:
        affected_systems.append("unknown")

    if any(k in combined for k in ("pool", "connection", "database", "postgres", "timeout")):
        category = "database"
    elif any(k in combined for k in ("5xx", "latency", "cpu", "memory", "error")):
        category = "service_health"
    else:
        category = "general"

    severity = "HIGH" if any(k in combined for k in ("down", "outage", "exhaust", "503", "critical")) else "MEDIUM"
    context = {
        "affected_systems": affected_systems,
        "category": category,
        "severity": severity,
        "symptoms": [title] if title else [],
    }
    return {
        "incident_context": context,
        "step_count": increment_step(state),
        "max_steps": state.get("max_steps", MAX_INVESTIGATION_STEPS),
        "audit_events": record_agent_event(state, "incident_understanding", "CONTEXT_EXTRACTED", context),
    }


def orchestrator_node(state: InvestigationState) -> dict[str, Any]:
    """Build the investigation plan and enforce the max-step limit."""
    plan = [
        "log_analysis",
        "monitoring",
        "database_diagnostic",
        "knowledge_retrieval",
        "historical_incident",
        "root_cause_analysis",
        "remediation_planning",
    ]
    step_count = increment_step(state)
    max_steps = int(state.get("max_steps", MAX_INVESTIGATION_STEPS))
    exceeded = step_count > max_steps
    updates: dict[str, Any] = {
        "investigation_plan": plan,
        "step_count": step_count,
        "audit_events": record_agent_event(
            state,
            "orchestrator",
            "PLAN_CREATED" if not exceeded else "MAX_STEPS_EXCEEDED",
            {"plan": plan, "step_count": step_count, "max_steps": max_steps},
        ),
    }
    if exceeded:
        updates.update(
            {
                "short_circuit": True,
                "status": "REQUIRES_HUMAN_REVIEW",
                "root_cause": "Investigation exceeded maximum step limit.",
                "confidence": "LOW",
                "recommended_action": "requires_human_review",
                "cited_evidence_ids": [],
                "summary": "Orchestrator halted investigation to respect step limits.",
            }
        )
    return updates


def log_analysis_node(state: InvestigationState) -> dict[str, Any]:
    """Analyze structured log summaries using deterministic Phase 3 log tools."""
    existing = state.get("evidence_bundle", {})
    if "analyze_log_errors" in existing:
        summary_data = existing["analyze_log_errors"]
        findings = {
            "total_errors": summary_data.get("data", {}).get("total_errors", 0),
            "status": summary_data.get("status", "ok"),
            "evidence_ids": [summary_data.get("evidence_id", "")],
        }
        return {
            "log_findings": findings,
            "step_count": increment_step(state),
            "audit_events": record_agent_event(state, "log_analysis", "LOGS_ANALYZED", findings),
        }

    summary_res = analyze_log_errors(limit=50)
    errors_res = collect_logs(limit=15, level="ERROR")
    bundle, valid_ids = _merge_evidence(state, [summary_res, errors_res])
    findings = {
        "total_errors": summary_res.data.get("total_errors", 0) if summary_res.status == "ok" else 0,
        "status": summary_res.status,
        "evidence_ids": [summary_res.evidence_id, errors_res.evidence_id],
    }
    return {
        "evidence_bundle": bundle,
        "valid_evidence_ids": valid_ids,
        "log_findings": findings,
        "step_count": increment_step(state),
        "audit_events": record_agent_event(state, "log_analysis", "LOGS_ANALYZED", findings),
    }


def monitoring_node(state: InvestigationState) -> dict[str, Any]:
    """Inspect service health and Prometheus metrics."""
    existing = state.get("evidence_bundle", {})
    if "check_service_health" in existing:
        health_entry = existing["check_service_health"]
        health_ok = health_entry.get("status") == "ok"
        findings = {
            "health_ok": health_ok,
            "pool_metric_status": existing.get("query_prometheus_metrics", {}).get("status", "skipped"),
            "error_metric_status": existing.get("query_prometheus_metrics", {}).get("status", "skipped"),
            "evidence_ids": [health_entry.get("evidence_id", "")],
        }
        total_errors = state.get("log_findings", {}).get("total_errors", 0)
        updates: dict[str, Any] = {
            "monitoring_findings": findings,
            "step_count": increment_step(state),
            "audit_events": record_agent_event(state, "monitoring", "METRICS_COLLECTED", findings),
        }
        if health_ok and total_errors == 0:
            updates["short_circuit"] = True
            updates["status"] = "INSUFFICIENT_EVIDENCE"
            updates["root_cause"] = "Service is healthy with no recent errors."
            updates["confidence"] = "HIGH"
            updates["cited_evidence_ids"] = [
                cid
                for cid in (
                    health_entry.get("evidence_id", ""),
                    existing.get("analyze_log_errors", {}).get("evidence_id", ""),
                )
                if cid
            ]
            updates["recommended_action"] = "none"
            updates["summary"] = "Healthy system; no remediation required."
        return updates

    health_res = check_service_health("payment-service")
    pool_res = query_prometheus_metrics("payment_db_pool_checked_out")
    err_res = query_prometheus_metrics("payment_5xx_total")
    bundle, valid_ids = _merge_evidence(state, [health_res, pool_res, err_res])
    findings = {
        "health_ok": health_res.status == "ok",
        "pool_metric_status": pool_res.status,
        "error_metric_status": err_res.status,
        "evidence_ids": [health_res.evidence_id, pool_res.evidence_id, err_res.evidence_id],
    }
    total_errors = state.get("log_findings", {}).get("total_errors", 0)
    updates: dict[str, Any] = {
        "evidence_bundle": bundle,
        "valid_evidence_ids": valid_ids,
        "monitoring_findings": findings,
        "step_count": increment_step(state),
        "audit_events": record_agent_event(state, "monitoring", "METRICS_COLLECTED", findings),
    }
    if health_res.status == "ok" and total_errors == 0:
        updates["short_circuit"] = True
        updates["status"] = "INSUFFICIENT_EVIDENCE"
        updates["root_cause"] = "Service is healthy with no recent errors."
        updates["confidence"] = "HIGH"
        updates["cited_evidence_ids"] = [
            health_res.evidence_id,
            bundle.get("analyze_log_errors", {}).get("evidence_id", ""),
        ]
        updates["cited_evidence_ids"] = [cid for cid in updates["cited_evidence_ids"] if cid]
        updates["recommended_action"] = "none"
        updates["summary"] = "Healthy system; no remediation required."
    return updates


def database_diagnostic_node(state: InvestigationState) -> dict[str, Any]:
    """Inspect PostgreSQL health and active sessions."""
    db_res = check_db_diagnostics()
    bundle, valid_ids = _merge_evidence(state, [db_res])
    sessions = db_res.data.get("sessions", []) if db_res.status == "ok" else []
    findings = {
        "status": db_res.status,
        "session_count": len(sessions),
        "evidence_ids": [db_res.evidence_id],
    }
    return {
        "evidence_bundle": bundle,
        "valid_evidence_ids": valid_ids,
        "db_sessions": sessions,
        "db_findings": findings,
        "step_count": increment_step(state),
        "audit_events": record_agent_event(state, "database_diagnostic", "DB_CHECKED", findings),
    }


def knowledge_retrieval_node(state: InvestigationState) -> dict[str, Any]:
    """Retrieve relevant runbooks and historical incidents with source references."""
    query = f"{state.get('title', '')} {state.get('description', '')}".strip()
    retrieval = get_knowledge_base().retrieve(query=query, top_k=3)
    sources = [r["source_path"] for r in retrieval["results"]]
    findings = {
        "status": "ok" if not retrieval["weak_match"] else "weak_match",
        "backend": retrieval["backend"],
        "weak_match": retrieval["weak_match"],
        "sources": sources,
        "passages": retrieval["results"],
    }
    return {
        "knowledge_findings": findings,
        "step_count": increment_step(state),
        "audit_events": record_agent_event(
            state,
            "knowledge_retrieval",
            "KNOWLEDGE_LOOKUP",
            {"status": findings["status"], "sources": sources, "weak_match": retrieval["weak_match"]},
        ),
    }


def historical_incident_node(state: InvestigationState) -> dict[str, Any]:
    """Retrieve recent incidents from OpsPilot metadata DB for symptom comparison."""
    res = get_recent_incidents(limit=5)
    findings = {
        "status": res.status,
        "count": res.data.get("count", 0) if res.status == "ok" else 0,
        "incidents": res.data.get("incidents", []) if res.status == "ok" else [],
    }
    return {
        "historical_findings": findings,
        "step_count": increment_step(state),
        "audit_events": record_agent_event(state, "historical_incident", "HISTORY_CHECKED", {"count": findings["count"]}),
    }


def root_cause_analysis_node(state: InvestigationState) -> dict[str, Any]:
    """Correlate agent findings via a single Groq call with strict evidence_id validation."""
    bundle = state.get("evidence_bundle", {})
    valid_ids = set(state.get("valid_evidence_ids", []))
    client = state.get("llm_client") or get_groq_client()

    if client is None:
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "root_cause": "LLM client unavailable.",
            "confidence": "LOW",
            "cited_evidence_ids": [],
            "alternatives": [],
            "missing_evidence": ["GROQ_API_KEY not configured"],
            "recommended_action": "requires_human_review",
            "summary": "GROQ_API_KEY not configured.",
            "step_count": increment_step(state),
            "audit_events": record_agent_event(state, "root_cause_analysis", "LLM_UNAVAILABLE", {}),
        }

    from opspilot.remediation.registry import ACTION_REGISTRY

    actions_desc = "\n".join(
        f"- {act.name}: {act.description} Risks: {'; '.join(act.risks) or 'None'}"
        for act in ACTION_REGISTRY.values()
    )
    settings = get_settings()
    prompt = (
        "You are an IT operations root cause analysis agent. Analyze the incident and evidence below.\n"
        "Return ONLY valid JSON with keys: root_cause (str), confidence (LOW|MEDIUM|HIGH), "
        "cited_evidence_ids (list of str from the provided evidence_id values), "
        "alternatives (list of str), missing_evidence (list of str), "
        "recommended_action (one of: recycle_payment_pool, none, requires_human_review), "
        "insufficient_evidence (bool), summary (str).\n"
        f"Available Remediation Actions:\n{actions_desc}\n"
        f"Incident Title: {state.get('title', '')}\n"
        f"Incident Description: {state.get('description', '')}\n"
        f"Incident Context: {json.dumps(state.get('incident_context', {}))}\n"
        f"Evidence:\n{json.dumps(bundle)}"
    )

    response_format = {
        "type": "json_schema",
        "json_schema": {
            "name": "root_cause_analysis",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "root_cause": {"type": "string"},
                    "confidence": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH"]},
                    "cited_evidence_ids": {"type": "array", "items": {"type": "string"}},
                    "alternatives": {"type": "array", "items": {"type": "string"}},
                    "missing_evidence": {"type": "array", "items": {"type": "string"}},
                    "recommended_action": {
                        "type": "string",
                        "enum": ["recycle_payment_pool", "none", "requires_human_review"],
                    },
                    "insufficient_evidence": {"type": "boolean"},
                    "summary": {"type": "string"},
                },
                "required": [
                    "root_cause",
                    "confidence",
                    "cited_evidence_ids",
                    "alternatives",
                    "missing_evidence",
                    "recommended_action",
                    "insufficient_evidence",
                    "summary",
                ],
                "additionalProperties": False,
            },
        },
    }

    parsed = None
    last_error = "Unknown LLM error"
    last_finish_reason = None

    for attempt in range(2):
        try:
            resp = client.chat.completions.create(
                model=settings.groq_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                max_tokens=settings.groq_max_tokens,
                extra_body={"reasoning_effort": settings.groq_reasoning_effort},
                response_format=response_format,
            )
            choice = resp.choices[0]
            last_finish_reason = getattr(choice, "finish_reason", None)
            raw_content = choice.message.content or ""
            usage = getattr(resp, "usage", None)
            logger.info(
                "Groq RCA attempt=%d finish_reason=%s empty=%s usage=%s",
                attempt + 1,
                last_finish_reason,
                not bool(raw_content.strip()),
                {
                    "prompt_tokens": getattr(usage, "prompt_tokens", None),
                    "completion_tokens": getattr(usage, "completion_tokens", None),
                    "total_tokens": getattr(usage, "total_tokens", None),
                }
                if usage
                else None,
            )
            cleaned = raw_content.strip()
            if not cleaned:
                last_error = f"Empty LLM output (finish_reason={last_finish_reason})"
                continue
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            parsed = json.loads(cleaned)
            break
        except Exception as exc:
            last_error = str(exc)
            logger.error("Groq root cause analysis attempt=%d failed: %s", attempt + 1, exc)

    if parsed is None:
        return {
            "status": "REQUIRES_HUMAN_REVIEW",
            "root_cause": "Investigation failed due to LLM error or invalid output.",
            "confidence": "LOW",
            "cited_evidence_ids": [],
            "alternatives": [],
            "missing_evidence": ["Valid LLM analysis response"],
            "recommended_action": "requires_human_review",
            "summary": last_error[:300],
            "step_count": increment_step(state),
            "audit_events": record_agent_event(
                state,
                "root_cause_analysis",
                "LLM_ERROR",
                {"error": last_error[:200], "finish_reason": last_finish_reason},
            ),
        }

    cited = parsed.get("cited_evidence_ids", [])
    if not isinstance(cited, list) or not cited or not all(cid in valid_ids for cid in cited):
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "root_cause": "LLM cited missing or non-existent evidence IDs.",
            "confidence": "LOW",
            "cited_evidence_ids": [],
            "alternatives": [],
            "missing_evidence": ["Valid cited evidence IDs"],
            "recommended_action": "requires_human_review",
            "summary": "Evidence ID validation failed.",
            "step_count": increment_step(state),
            "audit_events": record_agent_event(state, "root_cause_analysis", "EVIDENCE_VALIDATION_FAILED", {}),
        }

    action = parsed.get("recommended_action", "none")
    if action not in ALLOWED_ACTIONS:
        action = "requires_human_review"

    if parsed.get("insufficient_evidence") is True:
        status_val = "INSUFFICIENT_EVIDENCE"
    elif action == "requires_human_review":
        status_val = "REQUIRES_HUMAN_REVIEW"
    else:
        status_val = "AWAITING_APPROVAL"

    return {
        "status": status_val,
        "root_cause": str(parsed.get("root_cause", "")),
        "confidence": str(parsed.get("confidence", "MEDIUM")),
        "cited_evidence_ids": cited,
        "alternatives": parsed.get("alternatives", []) if isinstance(parsed.get("alternatives"), list) else [],
        "missing_evidence": parsed.get("missing_evidence", []) if isinstance(parsed.get("missing_evidence"), list) else [],
        "recommended_action": action,
        "summary": str(parsed.get("summary", "")),
        "step_count": increment_step(state),
        "audit_events": record_agent_event(
            state,
            "root_cause_analysis",
            "RCA_COMPLETED",
            {"status": status_val, "recommended_action": action},
        ),
    }


def remediation_planning_node(state: InvestigationState) -> dict[str, Any]:
    """Attach safe remediation metadata without executing any action."""
    action = state.get("recommended_action", "none")
    if action not in ALLOWED_ACTIONS:
        action = "requires_human_review"

    if action == "recycle_payment_pool":
        plan = {
            "action": action,
            "target_environment": "test",
            "requires_human_approval": True,
            "expected_outcome": "Closes stale pooled DB connections and restores payment-service availability.",
            "risks": ["Brief latency spike while connections are re-established."],
            "prerequisites": ["Human approval token", "Active payment-service admin endpoint"],
            "rollback_guidance": "No data mutation performed; re-check DB health if errors persist.",
        }
    elif action == "none":
        plan = {
            "action": action,
            "target_environment": "test",
            "requires_human_approval": False,
            "expected_outcome": "No corrective action required.",
            "risks": [],
            "prerequisites": [],
            "rollback_guidance": "N/A",
        }
    else:
        plan = {
            "action": "requires_human_review",
            "target_environment": "test",
            "requires_human_approval": True,
            "expected_outcome": "Escalate incident to an operator for manual investigation.",
            "risks": [],
            "prerequisites": [],
            "rollback_guidance": "N/A",
        }

    return {
        "recommended_action": action,
        "remediation_plan": plan,
        "step_count": increment_step(state),
        "audit_events": record_agent_event(state, "remediation_planning", "PLAN_READY", {"action": action}),
    }
