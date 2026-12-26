"""Test-only, authenticated fault injection endpoints (invisible to agents)."""

import hmac
import threading
from fastapi import APIRouter, Header, HTTPException, status

from services.payment_service.config import get_payment_settings
from services.payment_service.db import engine

router = APIRouter(prefix="/_internal/faults", tags=["internal"])

_lock = threading.Lock()
_held_connections: list = []


def _verify_fault_admin(x_fault_admin_token: str | None) -> None:
    """Ensure fault injection is enabled, configured, and authenticated."""
    settings = get_payment_settings()
    if settings.app_env.lower() == "production" or not settings.enable_fault_injection:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Disabled")
    if not settings.fault_admin_token:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not configured")
    if not x_fault_admin_token or not hmac.compare_digest(
        x_fault_admin_token, settings.fault_admin_token
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")


@router.post("/trigger")
def trigger_pool_exhaustion(
    x_fault_admin_token: str | None = Header(default=None, alias="X-Fault-Admin-Token"),
) -> dict[str, str]:
    """Hold all pool connections open via engine.connect() to reproduce pool exhaustion."""
    _verify_fault_admin(x_fault_admin_token)
    settings = get_payment_settings()
    target = settings.payment_pool_size + settings.payment_max_overflow

    with _lock:
        while len(_held_connections) < target:
            conn = engine.connect()
            _held_connections.append(conn)

    return {"status": "applied"}


@router.post("/reset")
def reset_faults(
    x_fault_admin_token: str | None = Header(default=None, alias="X-Fault-Admin-Token"),
) -> dict[str, str]:
    """Release held connections and dispose pool (testing only)."""
    _verify_fault_admin(x_fault_admin_token)
    with _lock:
        while _held_connections:
            conn = _held_connections.pop()
            try:
                conn.close()
            except Exception:
                pass
        engine.dispose()

    return {"status": "reset"}
