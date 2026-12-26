"""Health-check endpoint."""

import logging
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from opspilot.core.config import get_settings
from opspilot.db.session import get_db

router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> JSONResponse:
    """Verify application and database health; return 503 if DB check fails."""
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "healthy",
                "service": settings.app_name,
                "environment": settings.app_env,
                "database": "connected",
            },
        )
    except Exception as exc:
        logger.error("Health check database query failed: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "service": settings.app_name,
                "environment": settings.app_env,
                "database": "disconnected",
            },
        )
