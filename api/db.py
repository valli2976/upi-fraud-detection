"""Database tables. PostgreSQL in Docker; SQLite for quick local tests."""
import os
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

URL = os.getenv("DATABASE_URL", "sqlite:///./fraud.db")
engine = create_engine(URL, pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Transaction(Base):
    __tablename__ = "transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    txn_id: Mapped[str] = mapped_column(unique=True)
    user_id: Mapped[str] = mapped_column(index=True)
    amount: Mapped[float]
    user_avg_amount: Mapped[float]
    hour: Mapped[int]
    new_device: Mapped[bool]
    new_payee: Mapped[bool]
    txns_last_hour: Mapped[int]
    score: Mapped[float]
    risk: Mapped[str] = mapped_column(index=True)
    explanation: Mapped[str | None]
    explanation_source: Mapped[str | None]
    contributions: Mapped[list | None] = mapped_column(JSON)
    confirmed_fraud: Mapped[bool | None]  # analyst's verdict
    latency_ms: Mapped[float]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class User(Base):
    __tablename__ = "users"
    username: Mapped[str] = mapped_column(primary_key=True)
    password_hash: Mapped[str]
    role: Mapped[str]


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    txn_id: Mapped[str] = mapped_column(unique=True, index=True)
    amount: Mapped[float]
    score: Mapped[float]
    explanation: Mapped[str | None]
    status: Mapped[str] = mapped_column(default="OPEN", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class Audit(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str]
    action: Mapped[str]
    detail: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
