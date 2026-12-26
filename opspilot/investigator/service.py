"""Single-call Groq-based investigator with strict evidence ID validation."""

import json
import logging
from typing import Any

from opspilot.core.config import get_settings
from opspilot.llm.groq_client import get_groq_client
from opspilot.tools.database import check_db_diagnostics
from opspilot.tools.health import check_service_health
from opspilot.tools.logs import analyze_log_errors, collect_logs
from opspilot.tools.metrics import query_prometheus_metrics

logger = logging.getLogger(__name__)

ALLOWED_ACTIONS = {"recycle_payment_pool", "none", "requires_human_review"}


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


def investigate_incident(title: str, description: str, llm_client=None) -> dict[str, Any]:
    """Collect evidence and ask Groq to identify root cause and recommended action."""
    bundle, valid_ids, db_sessions = _collect_evidence()

    # Deterministic check: if payment-service is healthy and has 0 errors, no remediation needed
    health_ok = bundle["check_service_health"]["status"] == "ok"
    total_errors = bundle["analyze_log_errors"]["data"].get("total_errors", 0)
    if health_ok and total_errors == 0:
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "root_cause": "Service is healthy with no recent errors.",
            "confidence": "HIGH",
            "cited_evidence_ids": [
                bundle["check_service_health"]["evidence_id"],
                bundle["analyze_log_errors"]["evidence_id"],
            ],
            "recommended_action": "none",
            "summary": "Healthy system; no remediation required.",
            "pre_sessions": db_sessions,
            "valid_evidence_ids": sorted(valid_ids),
        }

    client = llm_client or get_groq_client()
    if client is None:
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "root_cause": "LLM client unavailable.",
            "confidence": "LOW",
            "cited_evidence_ids": [],
            "recommended_action": "requires_human_review",
            "summary": "GROQ_API_KEY not configured.",
            "pre_sessions": db_sessions,
            "valid_evidence_ids": sorted(valid_ids),
        }

    settings = get_settings()
    prompt = (
        "You are an IT operations investigator. Analyze the incident and evidence below.\n"
        "Return ONLY valid JSON with keys: root_cause (str), confidence (LOW|MEDIUM|HIGH), "
        "cited_evidence_ids (list of str from the provided evidence_id values), "
        "recommended_action (one of: recycle_payment_pool, none, requires_human_review), "
        "insufficient_evidence (bool), summary (str).\n"
        f"Incident Title: {title}\n"
        f"Incident Description: {description}\n"
        f"Evidence:\n{json.dumps(bundle)}"
    )

    try:
        resp = client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=500,
        )
        raw_content = resp.choices[0].message.content or ""
        # Strip markdown code fences if present
        cleaned = raw_content.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        parsed = json.loads(cleaned)
    except Exception as exc:
        logger.error("Groq investigation failed: %s", exc)
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "root_cause": "Investigation failed due to LLM error or invalid output.",
            "confidence": "LOW",
            "cited_evidence_ids": [],
            "recommended_action": "requires_human_review",
            "summary": str(exc)[:300],
            "pre_sessions": db_sessions,
            "valid_evidence_ids": sorted(valid_ids),
        }

    cited = parsed.get("cited_evidence_ids", [])
    if not isinstance(cited, list) or not cited or not all(cid in valid_ids for cid in cited):
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "root_cause": "LLM cited missing or non-existent evidence IDs.",
            "confidence": "LOW",
            "cited_evidence_ids": [],
            "recommended_action": "requires_human_review",
            "summary": "Evidence ID validation failed.",
            "pre_sessions": db_sessions,
            "valid_evidence_ids": sorted(valid_ids),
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
        "recommended_action": action,
        "summary": str(parsed.get("summary", "")),
        "pre_sessions": db_sessions,
        "valid_evidence_ids": sorted(valid_ids),
    }
