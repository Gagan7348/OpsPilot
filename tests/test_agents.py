"""Unit tests for Phase 5 multi-agent investigation graph."""

import json
from types import SimpleNamespace
from unittest.mock import patch

from opspilot.agents.graph import run_investigation_graph
from opspilot.tools.base import ToolResult


def _make_tool(name: str, evidence_id: str, status: str = "ok", data: dict | None = None) -> ToolResult:
    return ToolResult(
        tool_name=name,
        status=status,
        source=f"test:{name}",
        evidence_id=evidence_id,
        data=data or {},
    )


def _mock_llm(payload: dict):
    content = json.dumps(payload)
    resp = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_: resp)))


def test_healthy_system_short_circuits():
    with (
        patch("opspilot.agents.nodes.analyze_log_errors", return_value=_make_tool("analyze_log_errors", "ev-log", data={"total_errors": 0})),
        patch("opspilot.agents.nodes.collect_logs", return_value=_make_tool("collect_logs", "ev-err", data={"lines": []})),
        patch("opspilot.agents.nodes.check_service_health", return_value=_make_tool("check_service_health", "ev-health", status="ok")),
        patch("opspilot.agents.nodes.query_prometheus_metrics", return_value=_make_tool("query_prometheus_metrics", "ev-metric", status="ok")),
    ):
        res = run_investigation_graph("Minor slowdown", "Checking payment service")
    assert res["status"] == "INSUFFICIENT_EVIDENCE"
    assert res["recommended_action"] == "none"
    assert "ev-health" in res["cited_evidence_ids"]
    assert len(res["agent_audit"]) >= 4


def test_max_steps_limit_halts_investigation():
    res = run_investigation_graph("Payment outage", "503 errors", max_steps=1)
    assert res["status"] == "REQUIRES_HUMAN_REVIEW"
    assert res["recommended_action"] == "requires_human_review"
    assert any(e["event_type"] == "MAX_STEPS_EXCEEDED" for e in res["agent_audit"])


def test_full_graph_flow_with_valid_evidence():
    llm = _mock_llm(
        {
            "root_cause": "DB connection pool exhausted",
            "confidence": "HIGH",
            "cited_evidence_ids": ["ev-log", "ev-db"],
            "alternatives": ["Transient network blip"],
            "missing_evidence": [],
            "recommended_action": "recycle_payment_pool",
            "insufficient_evidence": False,
            "summary": "Pool exhausted in payment-service.",
        }
    )
    with (
        patch("opspilot.agents.nodes.analyze_log_errors", return_value=_make_tool("analyze_log_errors", "ev-log", data={"total_errors": 5})),
        patch("opspilot.agents.nodes.collect_logs", return_value=_make_tool("collect_logs", "ev-err", data={"lines": ["TimeoutError"]})),
        patch("opspilot.agents.nodes.check_service_health", return_value=_make_tool("check_service_health", "ev-health", status="error")),
        patch("opspilot.agents.nodes.query_prometheus_metrics", return_value=_make_tool("query_prometheus_metrics", "ev-metric", status="ok")),
        patch("opspilot.agents.nodes.check_db_diagnostics", return_value=_make_tool("check_db_diagnostics", "ev-db", status="ok", data={"sessions": [{"pid": 1, "backend_start": "t0"}]})),
        patch("opspilot.agents.nodes.get_recent_incidents", return_value=_make_tool("get_recent_incidents", "ev-inc", status="ok", data={"count": 0, "incidents": []})),
    ):
        res = run_investigation_graph("Payment 503", "DB pool timeout", llm_client=llm)
    assert res["status"] == "AWAITING_APPROVAL"
    assert res["recommended_action"] == "recycle_payment_pool"
    assert res["remediation_plan"]["requires_human_approval"] is True
    assert res["pre_sessions"] == [{"pid": 1, "backend_start": "t0"}]
    assert res["alternatives"] == ["Transient network blip"]
    assert len(res["investigation_plan"]) == 7
    assert any(e["agent"] == "remediation_planning" for e in res["agent_audit"])


def test_hallucinated_evidence_id_rejected():
    llm = _mock_llm(
        {
            "root_cause": "Fake cause",
            "confidence": "HIGH",
            "cited_evidence_ids": ["non-existent-id"],
            "recommended_action": "recycle_payment_pool",
            "insufficient_evidence": False,
            "summary": "Bad citation.",
        }
    )
    with (
        patch("opspilot.agents.nodes.analyze_log_errors", return_value=_make_tool("analyze_log_errors", "ev-log", data={"total_errors": 3})),
        patch("opspilot.agents.nodes.collect_logs", return_value=_make_tool("collect_logs", "ev-err", data={"lines": ["Error"]})),
        patch("opspilot.agents.nodes.check_service_health", return_value=_make_tool("check_service_health", "ev-health", status="error")),
        patch("opspilot.agents.nodes.query_prometheus_metrics", return_value=_make_tool("query_prometheus_metrics", "ev-metric", status="ok")),
        patch("opspilot.agents.nodes.check_db_diagnostics", return_value=_make_tool("check_db_diagnostics", "ev-db", status="ok", data={"sessions": []})),
        patch("opspilot.agents.nodes.get_recent_incidents", return_value=_make_tool("get_recent_incidents", "ev-inc", status="ok", data={"count": 0, "incidents": []})),
    ):
        res = run_investigation_graph("Payment 503", "Errors", llm_client=llm)
    assert res["status"] == "INSUFFICIENT_EVIDENCE"
    assert res["recommended_action"] == "requires_human_review"
    assert res["cited_evidence_ids"] == []


def test_rca_empty_truncated_and_api_error_return_requires_human_review():
    from types import SimpleNamespace

    empty_llm = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **_kw: SimpleNamespace(
                    choices=[SimpleNamespace(finish_reason="length", message=SimpleNamespace(content=""))],
                    usage=SimpleNamespace(prompt_tokens=10, completion_tokens=10, total_tokens=20),
                )
            )
        )
    )
    trunc_llm = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **_kw: SimpleNamespace(
                    choices=[SimpleNamespace(finish_reason="length", message=SimpleNamespace(content='{"root_cause": "pool'))],
                    usage=None,
                )
            )
        )
    )

    def _raise(**_kw):
        raise RuntimeError("Groq API 500")

    err_llm = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_raise)))

    with (
        patch("opspilot.agents.nodes.analyze_log_errors", return_value=_make_tool("analyze_log_errors", "ev-log", data={"total_errors": 3})),
        patch("opspilot.agents.nodes.collect_logs", return_value=_make_tool("collect_logs", "ev-err", data={"lines": ["Error"]})),
        patch("opspilot.agents.nodes.check_service_health", return_value=_make_tool("check_service_health", "ev-health", status="error")),
        patch("opspilot.agents.nodes.query_prometheus_metrics", return_value=_make_tool("query_prometheus_metrics", "ev-metric", status="ok")),
        patch("opspilot.agents.nodes.check_db_diagnostics", return_value=_make_tool("check_db_diagnostics", "ev-db", status="ok", data={"sessions": []})),
        patch("opspilot.agents.nodes.get_recent_incidents", return_value=_make_tool("get_recent_incidents", "ev-inc", status="ok", data={"count": 0, "incidents": []})),
    ):
        assert run_investigation_graph("Payment 503", "Errors", llm_client=empty_llm)["status"] == "REQUIRES_HUMAN_REVIEW"
        assert run_investigation_graph("Payment 503", "Errors", llm_client=trunc_llm)["status"] == "REQUIRES_HUMAN_REVIEW"
        assert run_investigation_graph("Payment 503", "Errors", llm_client=err_llm)["status"] == "REQUIRES_HUMAN_REVIEW"


def test_groq_request_kwargs_match_installed_sdk():
    import inspect
    from groq import Groq

    sig = inspect.signature(Groq(api_key="dummy").chat.completions.create)
    captured_kwargs = {}

    def _spy_create(**kwargs):
        captured_kwargs.update(kwargs)
        sig.bind(**kwargs)
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="stop",
                    message=SimpleNamespace(
                        content=json.dumps(
                            {
                                "root_cause": "Pool exhausted",
                                "confidence": "HIGH",
                                "cited_evidence_ids": ["ev-log"],
                                "alternatives": [],
                                "missing_evidence": [],
                                "recommended_action": "recycle_payment_pool",
                                "insufficient_evidence": False,
                                "summary": "Pool exhausted",
                            }
                        )
                    ),
                )
            ],
            usage=None,
        )

    spy_llm = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_spy_create)))
    with (
        patch("opspilot.agents.nodes.analyze_log_errors", return_value=_make_tool("analyze_log_errors", "ev-log", data={"total_errors": 3})),
        patch("opspilot.agents.nodes.collect_logs", return_value=_make_tool("collect_logs", "ev-err", data={"lines": ["Error"]})),
        patch("opspilot.agents.nodes.check_service_health", return_value=_make_tool("check_service_health", "ev-health", status="error")),
        patch("opspilot.agents.nodes.query_prometheus_metrics", return_value=_make_tool("query_prometheus_metrics", "ev-metric", status="ok")),
        patch("opspilot.agents.nodes.check_db_diagnostics", return_value=_make_tool("check_db_diagnostics", "ev-db", status="ok", data={"sessions": []})),
        patch("opspilot.agents.nodes.get_recent_incidents", return_value=_make_tool("get_recent_incidents", "ev-inc", status="ok", data={"count": 0, "incidents": []})),
    ):
        res = run_investigation_graph("Payment 503", "Errors", llm_client=spy_llm)
    assert res["status"] == "AWAITING_APPROVAL"
    assert "extra_body" in captured_kwargs
