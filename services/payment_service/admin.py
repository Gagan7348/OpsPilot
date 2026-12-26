"""Authenticated, allowlisted remediation endpoints for Payment Service."""

import hmac
from fastapi import APIRouter, Header, HTTPException, status

from services.payment_service.config import get_payment_settings
from services.payment_service.db import engine, recycle_stuck_connections

router = APIRouter(prefix="/admin/remediate", tags=["remediation"])


def _verify_remediation_admin(x_remediation_token: str | None) -> None:
    """Verify remediation admin token."""
    settings = get_payment_settings()
    if not settings.remediation_admin_token:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not configured")
    if not x_remediation_token or not hmac.compare_digest(
        x_remediation_token, settings.remediation_admin_token
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")


@router.post("/recycle-pool")
def recycle_pool(
    x_remediation_token: str | None = Header(default=None, alias="X-Remediation-Token"),
) -> dict[str, int | str]:
    """Close stuck connections held beyond max_age_seconds and recreate the pool."""
    _verify_remediation_admin(x_remediation_token)
    settings = get_payment_settings()
    closed = recycle_stuck_connections(settings.pool_recycle_max_age_seconds)
    return {
        "status": "recycled",
        "closed_connections": closed,
        "pool_size": engine.pool.size(),
        "checked_out": engine.pool.checkedout(),
    }
