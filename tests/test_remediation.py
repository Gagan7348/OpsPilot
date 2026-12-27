"""Unit tests for Phase 6 secure remediation registry and backend validation."""

import pytest
from opspilot.remediation.registry import (
    RemediationValidationError,
    validate_remediation_request,
)


def test_valid_action_in_test_env():
    action = validate_remediation_request(
        action_name="recycle_payment_pool",
        target_environment="test",
        parameters={},
        version="1.0",
    )
    assert action.name == "recycle_payment_pool"
    assert action.endpoint_path == "/admin/remediate/recycle-pool"


@pytest.mark.parametrize("env", ["production", "prod", "staging", "unknown"])
def test_blocks_production_and_unknown_environments(env):
    with pytest.raises(RemediationValidationError, match="blocked"):
        validate_remediation_request(
            action_name="recycle_payment_pool",
            target_environment=env,
        )


def test_rejects_unlisted_action():
    with pytest.raises(RemediationValidationError, match="allowlist"):
        validate_remediation_request(
            action_name="drop_database",
            target_environment="test",
        )


def test_rejects_version_mismatch():
    with pytest.raises(RemediationValidationError, match="version mismatch"):
        validate_remediation_request(
            action_name="recycle_payment_pool",
            target_environment="test",
            version="2.0",
        )


def test_rejects_arbitrary_parameters():
    with pytest.raises(RemediationValidationError, match="Invalid parameters"):
        validate_remediation_request(
            action_name="recycle_payment_pool",
            target_environment="test",
            parameters={"sql": "DELETE FROM payments;"},
        )
