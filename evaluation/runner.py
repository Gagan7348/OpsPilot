"""Evaluation runner comparing plain LLM baseline vs. OpsPilot agent workflow."""

import time
from typing import Any, Callable

from evaluation.metrics import aggregate_scores, load_ground_truth, score_prediction


def _run_system(
    runner: Callable[[str], dict[str, Any]],
    scenario_ids: list[str],
    ground_truth: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    scored: list[dict[str, Any]] = []
    for sid in scenario_ids:
        start = time.perf_counter()
        pred = dict(runner(sid))
        if "elapsed_seconds" not in pred:
            pred["elapsed_seconds"] = time.perf_counter() - start
        entry = score_prediction(pred, ground_truth[sid])
        entry["scenario_id"] = sid
        scored.append(entry)
    return scored, aggregate_scores(scored)


def run_comparison(
    scenario_ids: list[str],
    baseline_runner: Callable[[str], dict[str, Any]],
    opspilot_runner: Callable[[str], dict[str, Any]],
    ground_truth: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run both approaches on the same scenarios and return actual measured metrics."""
    gt = ground_truth if ground_truth is not None else load_ground_truth()
    unknown = [sid for sid in scenario_ids if sid not in gt]
    if unknown:
        raise ValueError(f"Unknown scenario IDs not in ground truth: {unknown}")

    baseline_runs, baseline_summary = _run_system(baseline_runner, scenario_ids, gt)
    opspilot_runs, opspilot_summary = _run_system(opspilot_runner, scenario_ids, gt)

    return {
        "scenario_ids": list(scenario_ids),
        "plain_llm_baseline": {
            "summary": baseline_summary,
            "runs": baseline_runs,
        },
        "opspilot_agent": {
            "summary": opspilot_summary,
            "runs": opspilot_runs,
        },
    }
