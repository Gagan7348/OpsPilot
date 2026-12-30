"""Allowlisted remediation action registry and strict backend validation."""

from dataclasses import dataclass, field
from typing import Any
import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from opspilot.core.config import get_settings

BLOCKED_ENVIRONMENTS = {"production", "prod"}
ALLOWED_ENVIRONMENTS = {"development", "test"}


class RemediationValidationError(ValueError):
    """Raised when a remediation action, parameter, version, or target is disallowed."""


class EmptyParams(BaseModel):
    """Strict empty parameter model — rejects any arbitrary parameters."""

    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True)
class RemediationAction:
    """Definition of an allowlisted remediation action."""

    name: str
    version: str
    description: str
    endpoint_path: str
    param_model: type[BaseModel]
    allowed_environments: frozenset[str] = field(default_factory=lambda: frozenset(ALLOWED_ENVIRONMENTS))
    timeout_seconds: float = 10.0
    rollback_guidance: str = ""
    risks: tuple[str, ...] = ()


ACTION_REGISTRY: dict[str, RemediationAction] = {
    "recycle_payment_pool": RemediationAction(
        name="recycle_payment_pool",
        version="1.0",
        description=(
            "Closes payment service database connections held beyond the age limit and recreates the pool. "
            "Applies when evidence shows the application pool is full while the database is reachable. "
            "Do not use if the database is unreachable or errors are unrelated to the pool."
        ),
        endpoint_path="/admin/remediate/recycle-pool",
        param_model=EmptyParams,
        timeout_seconds=10.0,
        rollback_guidance="No data mutation performed; re-check DB health if errors persist.",
        risks=("Long-running legitimate requests may be interrupted.",),
    ),
}


def validate_remediation_request(
    action_name: str,
    target_environment: str | None = None,
    parameters: dict[str, Any] | None = None,
    version: str | None = None,
) -> RemediationAction:
    """Validate action allowlist, version, parameters, and target environment."""
    settings = get_settings()
    env = (target_environment or settings.app_env or "").strip().lower()
    if env in BLOCKED_ENVIRONMENTS or env not in ALLOWED_ENVIRONMENTS:
        raise RemediationValidationError(
            f"Remediation is blocked for target environment '{env}'."
        )

    action = ACTION_REGISTRY.get(action_name)
    if action is None:
        raise RemediationValidationError(
            f"Action '{action_name}' is not in the remediation allowlist."
        )

    if version is not None and version != action.version:
        raise RemediationValidationError(
            f"Action version mismatch for '{action_name}': expected {action.version}, got {version}."
        )

    if env not in action.allowed_environments:
        raise RemediationValidationError(
            f"Action '{action_name}' is not permitted in environment '{env}'."
        )

    try:
        action.param_model.model_validate(parameters or {})
    except ValidationError as exc:
        raise RemediationValidationError(
            f"Invalid parameters for action '{action_name}': {exc}"
        ) from exc

    return action


def execute_remediation_action(
    action_name: str,
    target_environment: str | None = None,
    parameters: dict[str, Any] | None = None,
    version: str | None = None,
) -> dict[str, Any]:
    """Validate and execute an allowlisted remediation action via authenticated admin endpoint."""
    action = validate_remediation_request(
        action_name=action_name,
        target_environment=target_environment,
        parameters=parameters,
        version=version,
    )
    settings = get_settings()
    url = f"{settings.payment_service_url.rstrip('/')}{action.endpoint_path}"
    resp = httpx.post(
        url,
        headers={"X-Remediation-Token": settings.remediation_admin_token},
        timeout=action.timeout_seconds,
    )
    resp.raise_for_status()
    return resp.json()
