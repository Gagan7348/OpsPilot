"""Payment Service FastAPI application."""

from contextlib import asynccontextmanager
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
import time
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError, TimeoutError as SATimeoutError
from sqlalchemy.orm import Session

from services.payment_service.admin import router as admin_router
from services.payment_service.config import get_payment_settings
from services.payment_service.db import Payment, get_payment_db, init_payment_db
from services.payment_service.faults import router as faults_router
from services.payment_service.metrics import (
    REQUEST_DURATION_SECONDS,
    REQUESTS_TOTAL,
    render_metrics,
)


class JsonFormatter(logging.Formatter):
    """Single-line JSON log formatter."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        return json.dumps(payload)


def _configure_logging(level: str) -> None:
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    formatter = JsonFormatter()

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)

    root.handlers.clear()
    root.addHandler(stream_handler)

    log_path = os.getenv("PAYMENT_LOG_PATH", "/var/log/payment-service/app.log")
    log_dir = Path(log_path).parent
    if log_dir.exists() or os.getenv("ENABLE_FILE_LOGGING", "false").lower() == "true":
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_path, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)


settings = get_payment_settings()
_configure_logging(settings.log_level)
logger = logging.getLogger("payment_service")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_payment_db()
    logger.info("Payment Service started")
    yield


app = FastAPI(title="OpsPilot Payment Service", version="0.1.0", lifespan=lifespan)
app.include_router(faults_router)
app.include_router(admin_router)


@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    """Record access logs and Prometheus metrics for public endpoints only."""
    path = request.url.path
    is_internal = path.startswith("/_internal")
    start = time.perf_counter()

    response = await call_next(request)
    duration = time.perf_counter() - start

    if not is_internal and path != "/metrics":
        REQUESTS_TOTAL.labels(
            method=request.method,
            endpoint=path,
            status_code=str(response.status_code),
        ).inc()
        REQUEST_DURATION_SECONDS.labels(
            method=request.method,
            endpoint=path,
        ).observe(duration)
        logger.info(
            "http_request method=%s path=%s status=%s duration_ms=%.2f",
            request.method,
            path,
            response.status_code,
            duration * 1000,
        )

    return response


class PaymentCreate(BaseModel):
    order_id: str = Field(min_length=1, max_length=64)
    amount: float = Field(gt=0)
    currency: str = Field(default="USD", min_length=3, max_length=8)


class PaymentOut(BaseModel):
    id: int
    order_id: str
    amount: float
    currency: str
    status: str


@app.get("/health")
def health(db: Session = Depends(get_payment_db)) -> JSONResponse:
    """Check PostgreSQL connectivity; return 503 on timeout or DB error."""
    try:
        db.execute(text("SELECT 1"))
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={"status": "healthy", "database": "connected"},
        )
    except Exception as exc:
        logger.error("Health check failed: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "unhealthy", "database": "disconnected"},
        )


@app.get("/metrics")
def metrics() -> Response:
    """Expose Prometheus metrics."""
    payload, content_type = render_metrics()
    return Response(content=payload, media_type=content_type)


@app.post("/payments", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
def create_payment(
    body: PaymentCreate, db: Session = Depends(get_payment_db)
) -> PaymentOut:
    """Create a payment record in PostgreSQL."""
    try:
        payment = Payment(
            order_id=body.order_id,
            amount=body.amount,
            currency=body.currency,
            status="COMPLETED",
        )
        db.add(payment)
        db.commit()
        db.refresh(payment)
        return PaymentOut(
            id=payment.id,
            order_id=payment.order_id,
            amount=float(payment.amount),
            currency=payment.currency,
            status=payment.status,
        )
    except SATimeoutError as exc:
        logger.error("Database connection pool timeout during create_payment: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable",
        ) from exc
    except SQLAlchemyError as exc:
        logger.error("Database error during create_payment: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database error",
        ) from exc


@app.get("/payments/{payment_id}", response_model=PaymentOut)
def get_payment(payment_id: int, db: Session = Depends(get_payment_db)) -> PaymentOut:
    """Fetch a payment record by ID."""
    try:
        payment = db.get(Payment, payment_id)
    except SATimeoutError as exc:
        logger.error("Database connection pool timeout during get_payment: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable",
        ) from exc
    except SQLAlchemyError as exc:
        logger.error("Database error during get_payment: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database error",
        ) from exc

    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")

    return PaymentOut(
        id=payment.id,
        order_id=payment.order_id,
        amount=float(payment.amount),
        currency=payment.currency,
        status=payment.status,
    )
