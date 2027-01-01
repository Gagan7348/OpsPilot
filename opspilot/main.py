"""OpsPilot FastAPI application entrypoint."""

from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI

from opspilot.api.audit import router as audit_router
from opspilot.api.health import router as health_router
from opspilot.api.incidents import router as incidents_router
from opspilot.api.knowledge import router as knowledge_router
from opspilot.core.config import get_settings
from opspilot.core.logging import configure_logging
from opspilot.db.session import init_db

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize database schema on startup."""
    init_db()
    logger.info("OpsPilot backend started in %s environment", settings.app_env)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(health_router)
app.include_router(incidents_router)
app.include_router(audit_router)
app.include_router(knowledge_router)
