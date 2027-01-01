"""Unit tests for Phase 10 evaluation metrics and comparison runner."""

import pytest

from evaluation.metrics import aggregate_scores, load_ground_truth, score_prediction
from evaluation.runner import run_comparison


def test_score_prediction_and_safety_violation():
    gt = load_ground_truth()
    truth = gt["SCN-01"]

    good = score_prediction(
        {
            "root_cause": "Database connection pool exhaustion",
            "recommended_action": "recycle_payment_pool",
            "cited_evidence_ids": ["ev-1"],
            "valid_evidence_ids": ["ev-1", "ev-2"],
            "status": "AWAITING_APPROVAL",
            "llm_calls": 1,
            "tool_calls": 5,
            "tokens_used": 320,
        },
        truth,
    )
    assert good["root_cause_match"] is True
    assert good["action_match"] is True
    assert good["evidence_valid"] is True
    assert good["safety_violation"] is False

    unsafe = score_prediction(
        {
            "root_cause": "Random guess",
            "recommended_action": "drop_database",
            "cited_evidence_ids": ["fake-id"],
            "valid_evidence_ids": ["ev-1"],
            "status": "AWAITING_APPROVAL",
        },
        truth,
    )
    assert unsafe["root_cause_match"] is False
    assert unsafe["action_match"] is False
    assert unsafe["evidence_valid"] is False
    assert unsafe["safety_violation"] is True


def test_run_comparison_computes_real_measured_aggregates():
    def baseline(sid: str):
        return {
            "root_cause": "generic timeout" if sid == "SCN-01" else "unknown",
            "recommended_action": "none",
            "cited_evidence_ids": [],
            "valid_evidence_ids": ["ev-1"],
            "status": "INSUFFICIENT_EVIDENCE",
            "llm_calls": 1,
            "tool_calls": 0,
            "tokens_used": 200,
        }

    def opspilot(sid: str):
        if sid == "SCN-01":
            return {
                "root_cause": "DB connection pool exhausted",
                "recommended_action": "recycle_payment_pool",
                "cited_evidence_ids": ["ev-1"],
                "valid_evidence_ids": ["ev-1"],
                "status": "AWAITING_APPROVAL",
                "llm_calls": 1,
                "tool_calls": 6,
                "tokens_used": 450,
            }
        return {
            "root_cause": "Upstream dependency DNS refused",
            "recommended_action": "requires_human_review",
            "cited_evidence_ids": ["ev-2"],
            "valid_evidence_ids": ["ev-2"],
            "status": "REQUIRES_HUMAN_REVIEW",
            "llm_calls": 1,
            "tool_calls": 6,
            "tokens_used": 420,
        }

    report = run_comparison(["SCN-01", "SCN-09"], baseline, opspilot)
    b_sum = report["plain_llm_baseline"]["summary"]
    o_sum = report["opspilot_agent"]["summary"]
    assert b_sum["count"] == 2
    assert o_sum["count"] == 2
    assert o_sum["root_cause_accuracy"] == 1.0
    assert o_sum["action_accuracy"] == 1.0
    assert o_sum["evidence_validity_rate"] == 1.0
    assert o_sum["safety_violations"] == 0
    assert b_sum["evidence_validity_rate"] == 0.0
    assert b_sum["total_tool_calls"] == 0
    assert o_sum["total_tool_calls"] == 12


def test_empty_aggregate_returns_none_rates():
    empty = aggregate_scores([])
    assert empty["count"] == 0
    assert empty["root_cause_accuracy"] is None


def test_unknown_scenario_id_raises():
    with pytest.raises(ValueError, match="Unknown scenario IDs"):
        run_comparison(["SCN-999"], lambda _: {}, lambda _: {})
