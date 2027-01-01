"""Unit tests for Phase 9 scenario catalog and strict ground-truth isolation."""

import json
from pathlib import Path

from opspilot.knowledge.loader import load_knowledge_documents
from opspilot.scenarios.catalog import SCENARIO_CATALOG, get_scenario, list_scenarios

ROOT = Path(__file__).resolve().parents[1]
GT_PATH = ROOT / "evaluation" / "ground_truth" / "scenarios.json"


def test_all_12_scenarios_registered_with_metadata():
    scenarios = list_scenarios()
    assert len(scenarios) == 12
    assert any(s.misleading for s in scenarios)
    assert get_scenario("SCN-01").supported_remediation == "recycle_payment_pool"
    assert get_scenario("scn-09").misleading is True
    assert len(list_scenarios(category="database")) >= 3


def test_ground_truth_isolated_and_matches_catalog():
    assert GT_PATH.exists()
    gt = json.loads(GT_PATH.read_text(encoding="utf-8"))
    assert set(gt.keys()) == set(SCENARIO_CATALOG.keys())

    # Knowledge base must never index ground-truth files
    kb_docs = load_knowledge_documents()
    assert not any("ground_truth" in d.source_path.lower() for d in kb_docs)

    # Agent code must never reference evaluation/ground_truth
    for py_file in (ROOT / "opspilot" / "agents").glob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        assert "ground_truth" not in text
        assert "evaluation/ground_truth" not in text
