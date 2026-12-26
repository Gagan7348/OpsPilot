"""Groq client wrapper configured via environment variables."""

import logging
from groq import Groq

from opspilot.core.config import get_settings

logger = logging.getLogger(__name__)


def get_groq_client() -> Groq | None:
    """Return a configured Groq client, or None if GROQ_API_KEY is not set."""
    settings = get_settings()
    if not settings.groq_api_key:
        logger.warning("GROQ_API_KEY is not configured; LLM calls are disabled.")
        return None
    return Groq(
        api_key=settings.groq_api_key,
        timeout=settings.groq_timeout_seconds,
        max_retries=settings.groq_max_retries,
    )
