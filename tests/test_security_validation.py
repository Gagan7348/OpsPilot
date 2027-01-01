"""Automated Phase 12 security, safety, and hygiene validation tests."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
CODE_DIRS = [ROOT / "opspilot", ROOT / "services", ROOT / "frontend", ROOT / "evaluation"]


def _iter_python_files():
    for base in CODE_DIRS:
        if base.exists():
            yield from base.rglob("*.py")


def test_no_hardcoded_groq_api_keys_in_source():
    pattern = re.compile(r"gsk_[A-Za-z0-9]{20,}")
    for path in _iter_python_files():
        text = path.read_text(encoding="utf-8")
        assert not pattern.search(text), f"Potential hardcoded Groq key found in {path}"


def test_no_dangerous_execution_or_docker_socket_usage():
    forbidden = ("docker.sock", "subprocess.Popen", "subprocess.run", "os.system(", "eval(", "exec(")
    for path in _iter_python_files():
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in text, f"Forbidden pattern '{token}' found in {path}"


def test_docker_compose_has_no_docker_socket_mount():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "docker.sock" not in compose


def test_production_env_blocked_in_remediation_registry():
    from opspilot.remediation.registry import BLOCKED_ENVIRONMENTS

    assert "production" in BLOCKED_ENVIRONMENTS
    assert "prod" in BLOCKED_ENVIRONMENTS


def test_ground_truth_never_referenced_by_agents_or_kb():
    for py_file in (ROOT / "opspilot" / "agents").rglob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        assert "ground_truth" not in text, f"Agent code references ground_truth: {py_file}"

    for md_file in (ROOT / "knowledge_base").rglob("*.md"):
        assert "ground_truth" not in md_file.name.lower()


def test_sensitive_files_are_gitignored():
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore
    assert ".venv" in gitignore
