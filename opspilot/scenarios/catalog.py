"""Catalog of 12 operational incident scenarios (NO ground-truth root causes stored here)."""

from pydantic import BaseModel, Field


class ScenarioSpec(BaseModel):
    """Public metadata describing a testable operational incident scenario."""

    scenario_id: str
    name: str
    category: str
    severity: str = "HIGH"
    misleading: bool = False
    fault_injection_method: str
    observable_symptoms: list[str] = Field(default_factory=list)
    expected_signals: list[str] = Field(default_factory=list)
    supported_remediation: str = "requires_human_review"
    verification_criteria: list[str] = Field(default_factory=list)


SCENARIO_CATALOG: dict[str, ScenarioSpec] = {
    s.scenario_id: s
    for s in [
        ScenarioSpec(
            scenario_id="SCN-01",
            name="Database connection pool exhaustion",
            category="database",
            severity="CRITICAL",
            fault_injection_method="POST /_internal/faults/trigger (live)",
            observable_symptoms=["HTTP 503 on /payments", "QueuePool timeout logs"],
            expected_signals=["payment_db_pool_checked_out", "payment_5xx_total", "check_db_diagnostics"],
            supported_remediation="recycle_payment_pool",
            verification_criteria=["/health 200", "checked_out == 0", "test payment 201", "old PIDs gone"],
        ),
        ScenarioSpec(
            scenario_id="SCN-02",
            name="Database query timeout",
            category="database",
            severity="HIGH",
            misleading=True,
            fault_injection_method="synthetic_evidence (pg_sleep statement timeout)",
            observable_symptoms=["Elevated /payments latency", "HTTP 504/500 timeouts"],
            expected_signals=["statement timeout logs", "pg_stat_activity duration"],
            supported_remediation="requires_human_review",
            verification_criteria=["query duration returns to baseline", "no timeout errors"],
        ),
        ScenarioSpec(
            scenario_id="SCN-03",
            name="High database connection usage",
            category="database",
            severity="HIGH",
            fault_injection_method="synthetic_evidence (near max_connections)",
            observable_symptoms=["Active DB connections near ceiling", "Intermittent connect failures"],
            expected_signals=["check_db_diagnostics session_count"],
            supported_remediation="requires_human_review",
            verification_criteria=["active connections below threshold"],
        ),
        ScenarioSpec(
            scenario_id="SCN-04",
            name="Payment API high latency",
            category="service_health",
            severity="HIGH",
            misleading=True,
            fault_injection_method="synthetic_evidence (elevated P95 latency)",
            observable_symptoms=["Slow /payments responses", "No immediate pool timeout"],
            expected_signals=["request latency metric", "payment_db_pool_checked_out normal"],
            supported_remediation="requires_human_review",
            verification_criteria=["P95 latency within SLO"],
        ),
        ScenarioSpec(
            scenario_id="SCN-05",
            name="Increased HTTP 5xx errors",
            category="service_health",
            severity="CRITICAL",
            misleading=True,
            fault_injection_method="synthetic_evidence (5xx burst without pool exhaustion)",
            observable_symptoms=["Spike in payment_5xx_total", "Failed payment calls"],
            expected_signals=["payment_5xx_total", "analyze_log_errors"],
            supported_remediation="requires_human_review",
            verification_criteria=["5xx rate returns to 0"],
        ),
        ScenarioSpec(
            scenario_id="SCN-06",
            name="CPU utilization spike",
            category="infrastructure",
            severity="HIGH",
            misleading=True,
            fault_injection_method="synthetic_evidence (sustained 95% CPU)",
            observable_symptoms=["High latency", "CPU saturation alerts"],
            expected_signals=["CPU metric anomaly", "healthy DB pool"],
            supported_remediation="requires_human_review",
            verification_criteria=["CPU utilization below 70%"],
        ),
        ScenarioSpec(
            scenario_id="SCN-07",
            name="Memory pressure",
            category="infrastructure",
            severity="HIGH",
            fault_injection_method="synthetic_evidence (RSS near limit + restarts)",
            observable_symptoms=["Periodic 502/503 during restarts", "High memory usage"],
            expected_signals=["restart log events", "memory metric near limit"],
            supported_remediation="requires_human_review",
            verification_criteria=["stable RSS memory", "no restarts"],
        ),
        ScenarioSpec(
            scenario_id="SCN-08",
            name="Disk space exhaustion",
            category="infrastructure",
            severity="CRITICAL",
            fault_injection_method="synthetic_evidence (ENOSPC write errors)",
            observable_symptoms=["Log write failures", "Degraded service health"],
            expected_signals=["No space left on device logs"],
            supported_remediation="requires_human_review",
            verification_criteria=["write operations succeed", "free disk above threshold"],
        ),
        ScenarioSpec(
            scenario_id="SCN-09",
            name="Service dependency unavailable",
            category="dependency",
            severity="HIGH",
            misleading=True,
            fault_injection_method="synthetic_evidence (upstream DNS/connection refused)",
            observable_symptoms=["HTTP 503 on /payments", "DB pool checked_out == 0"],
            expected_signals=["connection refused logs", "healthy PostgreSQL"],
            supported_remediation="requires_human_review",
            verification_criteria=["dependency health 200", "503 errors stop"],
        ),
        ScenarioSpec(
            scenario_id="SCN-10",
            name="Database unavailable",
            category="database",
            severity="CRITICAL",
            fault_injection_method="docker stop postgres (live) or synthetic_evidence",
            observable_symptoms=["connection refused on port 5432", "HTTP 503"],
            expected_signals=["check_db_diagnostics error", "connection refused logs"],
            supported_remediation="requires_human_review",
            verification_criteria=["PostgreSQL accepts connections", "/health 200"],
        ),
        ScenarioSpec(
            scenario_id="SCN-11",
            name="Increased request failure rate",
            category="service_health",
            severity="MEDIUM",
            fault_injection_method="synthetic_evidence (elevated 4xx/5xx ratio)",
            observable_symptoms=["Rising client failure rate", "Mixed error codes"],
            expected_signals=["analyze_log_errors", "payment_5xx_total"],
            supported_remediation="requires_human_review",
            verification_criteria=["failure rate returns to baseline"],
        ),
        ScenarioSpec(
            scenario_id="SCN-12",
            name="Application configuration problem",
            category="configuration",
            severity="HIGH",
            fault_injection_method="synthetic_evidence (missing env token / bad config)",
            observable_symptoms=["403/500 immediately after restart", "Missing config log entries"],
            expected_signals=["startup/auth error logs", "check_service_health"],
            supported_remediation="requires_human_review",
            verification_criteria=["config validated", "requests succeed"],
        ),
    ]
}


def list_scenarios(category: str | None = None) -> list[ScenarioSpec]:
    items = list(SCENARIO_CATALOG.values())
    if category:
        wanted = category.strip().lower()
        items = [s for s in items if s.category.lower() == wanted]
    return items


def get_scenario(scenario_id: str) -> ScenarioSpec | None:
    return SCENARIO_CATALOG.get(scenario_id.strip().upper())
