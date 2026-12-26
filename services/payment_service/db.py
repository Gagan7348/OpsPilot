"""PostgreSQL database engine, pool, and Payment model."""

from collections.abc import Generator
from datetime import datetime, timezone
from sqlalchemy import DateTime, Integer, Numeric, String, create_engine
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
    pool_size=_settings.payment_pool_size,
    max_overflow=_settings.payment_max_overflow,
    pool_timeout=_settings.payment_pool_timeout,
    pool_pre_ping=True,
    future=True,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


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
