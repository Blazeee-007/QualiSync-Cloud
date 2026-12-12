import os
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, create_engine, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def now():
    return datetime.now(timezone.utc)


def uid():
    return str(uuid4())


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    username: Mapped[str] = mapped_column(String(80), primary_key=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(32))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Session(Base):
    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    username: Mapped[str] = mapped_column(ForeignKey("users.username"))
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class Transaction(Base):
    __tablename__ = "transactions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    inspection_id: Mapped[str] = mapped_column(String(36), unique=True)
    factory: Mapped[str] = mapped_column(String(16), index=True)
    machine: Mapped[str] = mapped_column(String(48))
    status: Mapped[str] = mapped_column(String(24), index=True)
    payload: Mapped[dict] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    replays: Mapped[int] = mapped_column(Integer, default=0)
    delivery_token: Mapped[str] = mapped_column(String(36), default=uid)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class Event(Base):
    __tablename__ = "transaction_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transaction_id: Mapped[str] = mapped_column(ForeignKey("transactions.id"), index=True)
    stage: Mapped[str] = mapped_column(String(24))
    component: Mapped[str] = mapped_column(String(40))
    status_code: Mapped[int | None]
    detail: Mapped[str] = mapped_column(Text, default="")
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Outbox(Base):
    __tablename__ = "outbox"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transaction_id: Mapped[str] = mapped_column(ForeignKey("transactions.id"), unique=True)
    available: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    traceparent: Mapped[str | None] = mapped_column(String(55))


class Incident(Base):
    __tablename__ = "incidents"
    signature: Mapped[str] = mapped_column(String(100), primary_key=True)
    id: Mapped[str] = mapped_column(String(36), unique=True, default=uid)
    title: Mapped[str] = mapped_column(String(150))
    severity: Mapped[str] = mapped_column(String(2))
    status: Mapped[str] = mapped_column(String(24), default="Detected")
    factory: Mapped[str] = mapped_column(String(16))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    resolved: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str] = mapped_column(Text, default="")
    assignee: Mapped[str | None] = mapped_column(ForeignKey("users.username"))
    root_cause: Mapped[str | None] = mapped_column(Text)
    sla_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Impact(Base):
    __tablename__ = "incident_transactions"
    signature: Mapped[str] = mapped_column(ForeignKey("incidents.signature"), primary_key=True)
    transaction_id: Mapped[str] = mapped_column(ForeignKey("transactions.id"), primary_key=True)


class Recovery(Base):
    __tablename__ = "recovery_requests"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    signature: Mapped[str] = mapped_column(ForeignKey("incidents.signature"))
    requester: Mapped[str] = mapped_column(ForeignKey("users.username"))
    approver: Mapped[str | None] = mapped_column(ForeignKey("users.username"))
    status: Mapped[str] = mapped_column(String(24), default="Pending")
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    completed: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Record(Base):
    __tablename__ = "erp_inspections"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    inspection_id: Mapped[str] = mapped_column(String(36), unique=True)
    payload: Mapped[dict] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(String(100))


class Audit(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category: Mapped[str] = mapped_column(String(24), index=True)
    actor: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(100))
    target: Mapped[str] = mapped_column(String(160))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Reconciliation(Base):
    __tablename__ = "reconciliation_jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    actor: Mapped[str] = mapped_column(ForeignKey("users.username"))
    result: Mapped[dict] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ReconciliationSchedule(Base):
    __tablename__ = "reconciliation_schedules"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("users.username"))
    interval_minutes: Mapped[int]
    next_run: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class QuarantinedInspection(Base):
    __tablename__ = "quarantined_inspections"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    digest: Mapped[str] = mapped_column(String(64))
    media_type: Mapped[str] = mapped_column(String(40))
    size_bytes: Mapped[int] = mapped_column(Integer)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    recipient: Mapped[str] = mapped_column(ForeignKey("users.username"), index=True)
    event: Mapped[str] = mapped_column(String(40))
    target: Mapped[str] = mapped_column(String(36))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AccessRequest(Base):
    __tablename__ = "access_requests"
    __table_args__ = (Index("uq_pending_access_request", "requester", unique=True,
                            postgresql_where=text("status = 'Pending'")),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    requester: Mapped[str] = mapped_column(ForeignKey("users.username"), index=True)
    requested_role: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(16), default="Pending")
    reviewer: Mapped[str | None] = mapped_column(ForeignKey("users.username"))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    reviewed: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Deployment(Base):
    __tablename__ = "deployments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    environment: Mapped[str] = mapped_column(String(32))
    version: Mapped[str] = mapped_column(String(80))
    commit: Mapped[str] = mapped_column(String(40))
    pipeline: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(16))
    validation: Mapped[str] = mapped_column(String(500))
    actor: Mapped[str] = mapped_column(ForeignKey("users.username"))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
DB = sessionmaker(engine, expire_on_commit=False)


def audit(db, actor, action, target, category="operations"):
    db.add(Audit(actor=actor, action=action, target=target, category=category))


def transition(db, tx, stage, component, detail="", status_code=None):
    tx.status = stage
    db.add(Event(transaction_id=tx.id, stage=stage, component=component,
                 detail=detail, status_code=status_code))
