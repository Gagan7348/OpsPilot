"""PostgreSQL database engine, pool event tracking, and Payment model."""

from collections.abc import Generator
from datetime import datetime, timezone
import threading
import time
from sqlalchemy import DateTime, Integer, Numeric, String, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from services.payment_service.config import get_payment_settings


class Base(DeclarativeBase):
    """Base ORM class for Payment Service."""


class Payment(Base):
    """Represents a payment transaction."""

    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_id: Mapped[str] = mapped_column(String(64), index=True)
    amount: Mapped[float] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    status: Mapped[str] = mapped_column(String(32), default="COMPLETED")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


_settings = get_payment_settings()
engine = create_engine(
    _settings.payment_database_url,
    connect_args={"application_name": _settings.payment_app_name},
    pool_size=_settings.payment_pool_size,
    max_overflow=_settings.payment_max_overflow,
    pool_timeout=_settings.payment_pool_timeout,
    pool_pre_ping=True,
    future=True,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

_conn_lock = threading.Lock()
_checked_out_conns: dict[int, dict] = {}


@event.listens_for(engine, "checkout")
def _on_checkout(dbapi_conn, _conn_record, _conn_proxy) -> None:
    pid = None
    try:
        pid = dbapi_conn.get_backend_pid()
    except Exception:
        pass
    with _conn_lock:
        _checked_out_conns[id(dbapi_conn)] = {
            "conn": dbapi_conn,
            "pid": pid,
            "checked_out_at": time.monotonic(),
        }


@event.listens_for(engine, "checkin")
def _on_checkin(dbapi_conn, _conn_record) -> None:
    with _conn_lock:
        _checked_out_conns.pop(id(dbapi_conn), None)


@event.listens_for(engine, "invalidate")
def _on_invalidate(dbapi_conn, _conn_record, _exception) -> None:
    with _conn_lock:
        _checked_out_conns.pop(id(dbapi_conn), None)


def recycle_stuck_connections(max_age_seconds: float) -> int:
    """Close checked-out connections held beyond max_age_seconds and recreate pool."""
    now = time.monotonic()
    closed_count = 0
    with _conn_lock:
        stuck_ids = [
            cid
            for cid, info in _checked_out_conns.items()
            if (now - info["checked_out_at"]) >= max_age_seconds
        ]
        for cid in stuck_ids:
            info = _checked_out_conns.pop(cid, None)
            if info and info["conn"] is not None:
                try:
                    info["conn"].close()
                except Exception:
                    pass
                closed_count += 1
    engine.dispose()
    return closed_count


def init_payment_db() -> None:
    """Create payment tables if they do not exist."""
    Base.metadata.create_all(bind=engine)


def get_payment_db() -> Generator[Session, None, None]:
    """Yield a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
