import asyncio
import csv
import hashlib
import hmac
import io
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool
from kombu import Connection
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from .auth import ROLES, authenticated, cache, hash_token, login, require, rotate, throttle
from . import azure_logs
from .copilot import configured_provider, draft
from .formats import MAX_BYTES, decode_inspection
from .incident_sla import SLA_TARGETS
from .operations import notify, notify_approvers, router as operations_router
from .reconciliation import reconcile_records
from .db import (DB, Audit, Event, Impact, Incident, Outbox, Reconciliation, Record,
                 QuarantinedInspection, ReconciliationSchedule, Recovery, Session, Setting,
                 Transaction, User, audit, now, transition, uid)
from .industrial import EQUIPMENT, FACTORIES, Inspection
from .telemetry import trace_headers, trace_request

app = FastAPI(title="QualiSync Cloud", version="0.1.0")
api = APIRouter(prefix="/api/v1")
requests = Counter("qualisync_http_requests", "HTTP responses", ["route", "status"])
latency = Histogram("qualisync_http_duration_seconds", "HTTP duration", ["route"])
runbooks_path = Path(__file__).resolve().parents[1] / "runbooks"


@app.middleware("http")
async def instrument(request, call_next):
    started = time.monotonic()
    response = await trace_request("qualisync-api", request, call_next)
    route = getattr(request.scope.get("route"), "path", "unmatched")
    if route != "/metrics":
        requests.labels(route, response.status_code).inc()
        latency.labels(route).observe(time.monotonic() - started)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": "Request validation failed"})


@app.get("/health/live")
def live():
    return {"status": "healthy"}


@app.get("/health/ready")
def ready():
    try:
        with DB() as db:
            db.execute(text("SELECT 1"))
        cache.ping()
    except Exception:
        raise HTTPException(503, "Database or cache unavailable") from None
    return {"status": "healthy"}


@app.get("/metrics", include_in_schema=False)
def prometheus():
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)


class Refresh(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=128)


@api.post("/auth/login")
def sign_in(body: Credentials, request: Request):
    throttle(request, "login", 20, 60)
    with DB.begin() as db:
        result = login(db, body.username, body.password)
    if not result:
        raise HTTPException(401, "Invalid credentials")
    return result


@api.post("/auth/refresh")
def refresh(body: Refresh, request: Request):
    throttle(request, "refresh", 30, 60)
    with DB.begin() as db:
        result = rotate(db, body.refresh_token)
    if not result:
        raise HTTPException(401, "Invalid session")
    return result


@api.post("/auth/logout")
def logout(body: Refresh, request: Request):
    throttle(request, "logout", 40, 60)
    with DB.begin() as db:
        session = db.scalar(select(Session).where(
            Session.digest == hash_token(body.refresh_token)).with_for_update())
        if session and not session.revoked:
            session.revoked = True
            audit(db, session.username, "session_revoked", "session", "security")
    return {"signed_out": True}


@api.get("/auth/me")
def whoami(user=Depends(authenticated)):
    return {"username": user.username, "role": user.role, "permissions": sorted(ROLES[user.role])}


@api.get("/users")
def users(user=Depends(require("identity"))):
    with DB() as db:
        return [{"username": row.username, "role": row.role, "active": row.active}
                for row in db.scalars(select(User).order_by(User.username))]


@api.get("/roles")
def roles(user=Depends(require("identity"))):
    return [{"role": role, "permissions": sorted(permissions)} for role, permissions in ROLES.items()]


def factory_auth(request: Request):
    throttle(request, "factory:" + request.url.path, 1800, 60)
    supplied = request.headers.get("X-Factory-Key", "")
    if not hmac.compare_digest(supplied.encode(), os.environ["FACTORY_KEY"].encode()):
        with DB.begin() as db:
            audit(db, "factory gateway", "invalid_factory_key", "inspections", "security")
        raise HTTPException(401, "Invalid factory credentials")


@api.post("/inspections", status_code=202)
def ingest(body: Inspection, authorization=Depends(factory_auth)):
    return persist_inspection(body)


@api.post("/inspections/import", status_code=202)
async def import_inspection(request: Request, authorization=Depends(factory_auth)):
    media_type = request.headers.get("content-type", "").split(";", 1)[0].lower()
    if media_type not in {"application/json", "application/xml", "text/xml", "text/csv", "application/soap+xml"}:
        raise HTTPException(415, "Unsupported inspection format")
    return await import_body(await read_inspection_body(request), media_type)


@api.post("/inspections/webhook", status_code=202)
async def signed_inspection(request: Request):
    await run_in_threadpool(throttle, request, "inspection-webhook", 120, 60)
    secret = os.environ.get("INSPECTION_WEBHOOK_SECRET")
    if not secret:
        raise HTTPException(503, "Inspection webhooks are disabled")
    if request.headers.get("content-type", "").split(";", 1)[0].lower() != "application/json":
        raise HTTPException(415, "Expected a JSON inspection")
    timestamp = request.headers.get("X-Inspection-Timestamp", "")
    signature = request.headers.get("X-Inspection-Signature", "")
    if not (timestamp.isascii() and timestamp.isdecimal() and len(timestamp) == 10
            and abs(time.time() - int(timestamp)) <= 300):
        raise HTTPException(401, "Invalid webhook timestamp or signature")
    body = await read_inspection_body(request)
    expected = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected.encode(), signature.encode()):
        raise HTTPException(401, "Invalid webhook timestamp or signature")
    return await import_body(body, "application/json")


async def read_inspection_body(request: Request) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Inspection exceeds payload limit")
        body.extend(chunk)
    return bytes(body)


async def import_body(body: bytes, media_type: str):
    try:
        inspection = decode_inspection(body, media_type)
    except ValueError:
        await run_in_threadpool(log_rejected_import, hashlib.sha256(body).hexdigest(), media_type, len(body))
        raise HTTPException(422, "Inspection failed format or schema validation") from None
    return await run_in_threadpool(persist_inspection, inspection)


def log_rejected_import(digest: str, media_type: str, size_bytes: int):
    with DB.begin() as db:
        row = QuarantinedInspection(digest=digest, media_type=media_type, size_bytes=size_bytes)
        db.add(row)
        db.flush()
        audit(db, "factory gateway", "inspection_import_rejected", row.id)


@api.get("/inspections/quarantine")
def quarantine(limit: int = Query(50, ge=1, le=100), user=Depends(require("operate"))):
    with DB() as db:
        rows = db.scalars(select(QuarantinedInspection)
                          .order_by(QuarantinedInspection.created.desc(), QuarantinedInspection.id).limit(limit))
        return [{"id": row.id, "digest": row.digest, "media_type": row.media_type,
                 "size_bytes": row.size_bytes, "created": row.created} for row in rows]


def persist_inspection(body: Inspection):
    payload = body.record()
    identifier = str(body.correlation_id)
    with DB.begin() as db:
        if db.get(Setting, "integration_enabled").value != "true":
            raise HTTPException(503, "Inspection integration is paused")
        created = db.scalar(insert(Transaction).values(id=identifier,
                             inspection_id=str(body.inspection_id), machine=body.machine,
                             factory=body.factory, payload=payload, status="Received")
                             .on_conflict_do_nothing().returning(Transaction.id))
        if created is None:
            existing = db.get(Transaction, identifier)
            if existing and existing.payload == payload:
                return {"correlation_id": identifier, "duplicate": True}
            raise HTTPException(409, "Conflicting correlation or inspection ID")
        tx = db.get(Transaction, identifier)
        for stage in ("Received", "Validated", "Queued"):
            transition(db, tx, stage, "gateway")
        db.add(Outbox(transaction_id=identifier, traceparent=trace_headers().get("traceparent")))
    return {"correlation_id": identifier, "duplicate": False}


@api.get("/factories")
def factories(user=Depends(require("view"))):
    with DB() as db:
        counts = dict(db.execute(select(Transaction.factory, func.count())
                                 .group_by(Transaction.factory)).all())
    return [{"factory": factory, "simulated": True, "equipment_count": len(EQUIPMENT),
             "inspections_received": counts.get(factory, 0)} for factory in FACTORIES]


@api.get("/equipment")
def equipment(user=Depends(require("view"))):
    return [{"factory": factory, "machine": f"{factory}-{kind}", "type": kind, "simulated": True}
            for factory in FACTORIES for kind in EQUIPMENT]


def simulation_state(db):
    enabled = os.environ.get("SIMULATION_ENABLED") == "true"
    return {"enabled": enabled, "state": db.get(Setting, "simulation").value if enabled else "stopped",
            "rate": float(db.get(Setting, "factory_rate").value),
            "factory_mode": db.get(Setting, "factory_mode").value if enabled else "normal",
            "relay_paused": enabled and db.get(Setting, "relay_paused").value == "true",
            "erp_mode": db.get(Setting, "erp_mode").value if enabled else "healthy", "simulated": True}


@api.get("/simulation/config")
def factory_config(authorization=Depends(factory_auth)):
    with DB() as db:
        state = simulation_state(db)
    return {key: state[key] for key in ("state", "rate", "factory_mode")}


@api.get("/simulation")
def simulation(user=Depends(require("view"))):
    with DB() as db:
        return simulation_state(db)


class SimulationChange(BaseModel):
    state: Literal["running", "paused", "stopped"] | None = None
    rate: float | None = Field(None, ge=0.1, le=8)
    erp_mode: Literal["healthy", "auth", "outage", "timeout", "rate", "server", "dropped"] | None = None
    factory_mode: Literal["normal", "invalid_json", "invalid_xml", "invalid_key", "duplicate"] | None = None
    relay_paused: bool | None = None


@api.patch("/simulation")
def configure_simulation(body: SimulationChange, user=Depends(require("operate"))):
    if os.environ.get("SIMULATION_ENABLED") != "true":
        raise HTTPException(403, "Simulation is disabled")
    with DB.begin() as db:
        for key, value in (("simulation", body.state), ("factory_rate", body.rate),
                           ("erp_mode", body.erp_mode), ("factory_mode", body.factory_mode),
                           ("relay_paused", str(body.relay_paused).lower() if body.relay_paused is not None else None)):
            if value is not None:
                db.get(Setting, key, with_for_update=True).value = str(value)
                audit(db, user.username, "simulation_changed", f"{key}={value}")
        return simulation_state(db)


def tx_summary(tx):
    return {"correlation_id": tx.id, "inspection_id": tx.inspection_id, "factory": tx.factory,
            "machine": tx.machine, "status": tx.status, "attempts": tx.attempts,
            "received_at": tx.created}


@api.get("/transactions")
def transactions(factory: str | None = None, status: str | None = None,
                 machine: str | None = None, correlation_id: UUID | None = None,
                 error_code: int | None = Query(None, ge=400, le=599),
                 since: datetime | None = None, until: datetime | None = None,
                 offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
                 user=Depends(require("view"))):
    query = select(Transaction)
    for column, value in ((Transaction.factory, factory), (Transaction.status, status),
                          (Transaction.machine, machine), (Transaction.id, str(correlation_id) if correlation_id else None)):
        if value is not None:
            query = query.where(column == value)
    if since is not None:
        query = query.where(Transaction.created >= since)
    if until is not None:
        query = query.where(Transaction.created <= until)
    if error_code is not None:
        query = query.where(select(Event.id).where(
            Event.transaction_id == Transaction.id, Event.stage == "Failed",
            Event.status_code == error_code).exists())
    with DB() as db:
        return [tx_summary(tx) for tx in db.scalars(
            query.order_by(Transaction.created.desc(), Transaction.id).offset(offset).limit(limit))]


@api.get("/transactions/{identifier}")
def transaction(identifier: UUID, user=Depends(require("view"))):
    with DB() as db:
        tx = db.get(Transaction, str(identifier))
        if tx is None:
            raise HTTPException(404, "Transaction not found")
        events = db.scalars(select(Event).where(Event.transaction_id == tx.id).order_by(Event.id))
        return {**tx_summary(tx), "payload": tx.payload, "timeline": [
            {"stage": event.stage, "component": event.component, "code": event.status_code,
             "evidence": event.detail, "time": event.created} for event in events]}


@api.get("/queues")
def queues(user=Depends(require("view"))):
    with DB() as db:
        counts = dict(db.execute(select(Transaction.status, func.count())
                                 .group_by(Transaction.status)).all())
        current = now()
        leased = db.scalar(select(func.count()).select_from(Outbox).where(Outbox.lease_until > current))
        unpublished = db.scalar(select(func.count()).select_from(Outbox)
                                .where(Outbox.lease_until.is_(None) | (Outbox.lease_until <= current)))
        return {"unpublished_outbox": unpublished, "published_awaiting_worker": leased,
                "queued_transactions": counts.get("Queued", 0),
                "scheduled_retries": counts.get("Retrying", 0),
                "dead_lettered_transactions": counts.get("Dead-lettered", 0),
                "replayed_transactions": counts.get("Replayed", 0)}


@api.get("/metrics")
def metrics(factory: str | None = None, since: datetime | None = None, user=Depends(require("view"))):
    statement = select(Transaction.status, func.count()).group_by(Transaction.status)
    history = select(func.date_trunc("minute", Transaction.created).label("bucket"),
                     func.count().label("received")).group_by("bucket").order_by(text("bucket DESC"))
    if factory:
        statement = statement.where(Transaction.factory == factory)
        history = history.where(Transaction.factory == factory)
    if since:
        statement = statement.where(Transaction.created >= since)
        history = history.where(Transaction.created >= since)
    with DB() as db:
        counts = dict(db.execute(statement).all())
        verified, dead = counts.get("Verified", 0), counts.get("Dead-lettered", 0)
        is_open = Incident.status.not_in(("Resolved", "Closed"))
        incident_stats = select(
            func.count().filter(is_open).label("open_count"),
            func.count().filter(is_open, Incident.severity == "P1").label("critical_count"),
            func.avg(func.extract("epoch", Incident.resolved - Incident.created)).label("restore_seconds"),
        ).select_from(Incident)
        if factory:
            incident_stats = incident_stats.where(Incident.factory == factory)
        if since:
            incident_stats = incident_stats.where(Incident.created >= since)
        incidents_now = db.execute(incident_stats).one()
        latest_reconciliation = db.scalar(select(Reconciliation).order_by(
            Reconciliation.created.desc(), Reconciliation.id).limit(1))
        recent = db.execute(history.limit(1440)).all()
        buckets = [{"time": row.bucket, "received": row.received} for row in reversed(recent)]
        return {"transactions": sum(counts.values()), "verified": verified, "failed": dead,
                "pending": sum(counts.get(status, 0) for status in ("Queued", "Replayed", "Retrying")),
                "open_incidents": incidents_now.open_count,
                "critical_incidents": incidents_now.critical_count,
                "average_restore_seconds": round(float(incidents_now.restore_seconds), 1)
                if incidents_now.restore_seconds is not None else None,
                "latest_reconciliation_accuracy": latest_reconciliation.result.get("accuracy")
                if latest_reconciliation else None,
                "delivery_rate": round(100 * verified / (verified + dead), 2) if verified + dead else None,
                "history": buckets, "updated": now()}


def event_cursor():
    with DB() as db:
        return db.scalar(select(func.max(Event.id))) or 0


@api.get("/events", response_class=StreamingResponse)
def live_events(request: Request, user=Depends(require("view"))):
    throttle(request, "events", 40, 60)

    async def updates():
        # Short streams periodically recheck session authorization.
        previous = None
        for _ in range(12):
            if await request.is_disconnected():
                return
            cursor = await run_in_threadpool(event_cursor)
            if cursor != previous:
                yield f"event: transactions\ndata: {cursor}\n\n"
                previous = cursor
            else:
                yield ": heartbeat\n\n"
            await asyncio.sleep(2)

    return StreamingResponse(updates(), media_type="text/event-stream",
                             headers={"X-Accel-Buffering": "no"})


@api.get("/services")
def services(user=Depends(require("view"))):
    dependencies = [{"service": "API", "state": "healthy"}]
    try:
        with DB() as db:
            db.execute(text("SELECT 1"))
        database = "healthy"
    except SQLAlchemyError:
        database = "unavailable"
    try:
        cache.ping()
        redis = "healthy"
        worker = "healthy" if cache.get("worker:heartbeat") else "unavailable"
    except Exception:
        redis = "unavailable"
        worker = "unknown"
    try:
        erp = "healthy" if httpx.get(os.environ["ERP_URL"] + "/health", timeout=2).is_success else "degraded"
    except httpx.RequestError:
        erp = "unavailable"
    try:
        with Connection(os.environ["BROKER_URL"], connect_timeout=2) as broker:
            broker.connect()
        rabbitmq = "healthy"
    except Exception:
        rabbitmq = "unavailable"
    return dependencies + [{"service": service, "state": state} for service, state in
                           (("PostgreSQL", database), ("Redis", redis),
                            ("RabbitMQ", rabbitmq), ("Processing worker", worker), ("Simulated ERP", erp))]


def integration_configuration(db):
    return {
        "source": "Factory Simulator",
        "destination": "Simulated ERP",
        "enabled": db.get(Setting, "integration_enabled").value == "true",
        "max_attempts": int(db.get(Setting, "integration_max_attempts").value),
        "simulated": True,
    }


@api.get("/integrations")
def integrations(user=Depends(require("view"))):
    with DB() as db:
        return integration_configuration(db)


class IntegrationUpdate(BaseModel):
    enabled: bool | None = None
    max_attempts: int | None = Field(None, ge=1, le=6)


@api.patch("/integrations")
def update_integration(body: IntegrationUpdate, user=Depends(require("configure"))):
    with DB.begin() as db:
        if body.enabled is not None:
            db.get(Setting, "integration_enabled", with_for_update=True).value = str(body.enabled).lower()
        if body.max_attempts is not None:
            db.get(Setting, "integration_max_attempts", with_for_update=True).value = str(body.max_attempts)
        audit(db, user.username, "integration_policy_changed", "simulated-erp", "security")
        return integration_configuration(db)


@api.get("/connectors")
def connectors(user=Depends(require("view"))):
    return [
        {"component": "Factory gateway", "protocol": "HTTP", "formats": "JSON, XML, CSV, SOAP 1.2", "auth": "API key"},
        {"component": "Inspection webhook", "protocol": "HTTP", "formats": "JSON",
         "auth": "HMAC-SHA256" if os.environ.get("INSPECTION_WEBHOOK_SECRET") else "Disabled"},
        {"component": "Simulated ERP", "protocol": "REST", "formats": "JSON", "auth": "Bearer token"},
    ]


def incident_by_id(db, identifier, lock=False):
    query = select(Incident).where(Incident.id == str(identifier))
    incident = db.scalar(query.with_for_update() if lock else query)
    if incident is None:
        raise HTTPException(404, "Incident not found")
    return incident


def impact_query(incident):
    return select(Transaction).join(Impact, Impact.transaction_id == Transaction.id).where(
        Impact.signature == incident.signature)


def incident_summary(incident):
    target = incident.created + SLA_TARGETS[incident.severity]
    return {**{field: getattr(incident, field) for field in
               ("id", "title", "severity", "status", "factory", "created", "resolved", "notes",
                "assignee", "root_cause")},
            "affected_service": "Simulated ERP", "resolution_target": target,
            "sla_breached": (incident.resolved or now()) > target}


@api.get("/incidents")
def incidents(user=Depends(require("view"))):
    with DB() as db:
        return [incident_summary(row) for row in db.scalars(
            select(Incident).order_by(Incident.created.desc()).limit(100))]


@api.get("/incidents/{identifier}")
def incident_detail(identifier: UUID, user=Depends(require("view"))):
    with DB() as db:
        incident = incident_by_id(db, identifier)
        impacted = db.scalars(impact_query(incident).order_by(Transaction.created.desc()).limit(100))
        timeline = db.scalars(select(Audit).where(Audit.target == incident.id,
                              Audit.action.startswith("incident_")).order_by(Audit.id.desc()).limit(100))
        return {**incident_summary(incident), "transactions": [tx_summary(tx) for tx in impacted],
                "timeline": [{"time": row.created, "actor": row.actor, "action": row.action} for row in timeline]}


@api.get("/alerts")
def alerts(limit: int = Query(50, ge=1, le=100), user=Depends(require("view"))):
    with DB() as db:
        rows = db.scalars(select(Incident).where(Incident.status.not_in(("Resolved", "Closed")))
                          .order_by(Incident.created.desc(), Incident.id).limit(limit))
        return [incident_summary(row) for row in rows]


class IncidentTriage(BaseModel):
    severity: Literal["P1", "P2", "P3", "P4"] | None = None
    assignee: str | None = Field(None, min_length=1, max_length=80)
    root_cause: str | None = Field(None, max_length=4000)


@api.patch("/incidents/{identifier}/triage")
def triage_incident(identifier: UUID, body: IncidentTriage, user=Depends(require("operate"))):
    with DB.begin() as db:
        incident = incident_by_id(db, identifier, lock=True)
        if incident.status in ("Resolved", "Closed"):
            raise HTTPException(409, "Triage requires an open incident")
        if "assignee" in body.model_fields_set and body.assignee is not None:
            assignee = db.get(User, body.assignee)
            if not assignee or not assignee.active or "operate" not in ROLES[assignee.role]:
                raise HTTPException(422, "Assignee must be an active incident operator")
        for field, value in body.model_dump(exclude_unset=True).items():
            if field != "severity" or value is not None:
                setattr(incident, field, value)
        audit(db, user.username, "incident_triage_updated", incident.id)
        return incident_summary(incident)


class IncidentUpdate(BaseModel):
    status: Literal["Acknowledged", "Investigating", "Mitigating", "Monitoring", "Resolved", "Closed"]
    notes: str = Field(default="", max_length=4000)


NEXT = {"Detected": "Acknowledged", "Acknowledged": "Investigating", "Investigating": "Mitigating",
        "Mitigating": "Monitoring", "Monitoring": "Resolved", "Resolved": "Closed"}


def recovery_scope(db, incident):
    pending = Transaction.status.in_(("Queued", "Processing", "Retrying", "Replayed"))
    unverified = ((Transaction.status != "Verified") | (Record.id.is_(None))
                  | (Record.payload != Transaction.payload))
    return db.execute(
        impact_query(incident).outerjoin(Record, Record.id == Transaction.id)
        .with_only_columns(func.count().filter(pending).label("pending"),
                           func.count().filter(unverified).label("unverified"),
                           maintain_column_froms=True)
    ).one()


@api.patch("/incidents/{identifier}")
def update_incident(identifier: UUID, body: IncidentUpdate, user=Depends(require("operate"))):
    with DB.begin() as db:
        incident = incident_by_id(db, identifier, lock=True)
        if NEXT.get(incident.status) != body.status:
            raise HTTPException(409, "Invalid incident transition")
        if body.status == "Resolved":
            if recovery_scope(db, incident).unverified:
                raise HTTPException(409, "All impacted transactions must pass delivery reconciliation")
            incident.resolved = now()
        incident.status = body.status
        if body.notes:
            incident.notes = body.notes
        audit(db, user.username, f"incident_{body.status.lower()}", incident.id)
        return incident_summary(incident)


class RecoveryRequest(BaseModel):
    incident_id: UUID


def recovery_summary(row):
    return {field: getattr(row, field) for field in
            ("id", "requester", "approver", "status", "created", "completed")}


@api.get("/recovery")
def recoveries(user=Depends(require("view"))):
    with DB() as db:
        return [{**recovery_summary(row), "incident_id": identifier} for row, identifier in
                db.execute(select(Recovery, Incident.id).join(Incident, Recovery.signature == Incident.signature)
                           .order_by(Recovery.created.desc()).limit(100))]


@api.post("/recovery", status_code=201)
def request_recovery(body: RecoveryRequest, user=Depends(require("request"))):
    if os.environ.get("SIMULATION_ENABLED") != "true":
        raise HTTPException(403, "Lab recovery is disabled")
    with DB.begin() as db:
        incident = incident_by_id(db, body.incident_id, lock=True)
        if incident.status in {"Closed", "Resolved"} or not db.scalar(
            impact_query(incident).where(Transaction.status == "Dead-lettered", Transaction.replays < 3).limit(1)):
            raise HTTPException(409, "Recovery requires an open incident and dead-lettered transactions")
        if db.scalar(select(Recovery).where(Recovery.signature == incident.signature,
                                            Recovery.status.in_(("Pending", "Executing")))):
            raise HTTPException(409, "An active recovery already exists")
        row = Recovery(signature=incident.signature, requester=user.username)
        db.add(row)
        db.flush()
        audit(db, user.username, "recovery_requested", row.id)
        notify_approvers(db, user.username, row.id)
        return recovery_summary(row)


@api.post("/recovery/{identifier}/approve")
def approve(identifier: UUID, user=Depends(require("approve"))):
    if os.environ.get("SIMULATION_ENABLED") != "true":
        raise HTTPException(403, "Lab recovery is disabled")
    with DB.begin() as db:
        row = db.get(Recovery, str(identifier), with_for_update=True)
        if row is None:
            raise HTTPException(404, "Recovery not found")
        if row.requester == user.username:
            audit(db, user.username, "self_approval_denied", row.id, "security")
            db.commit()
            raise HTTPException(403, "A different person must approve recovery")
        if row.status != "Pending":
            raise HTTPException(409, "Recovery already processed")
        incident = db.get(Incident, row.signature)
        if incident.status in {"Resolved", "Closed"}:
            raise HTTPException(409, "Incident is already resolved")
        candidates = list(db.scalars(impact_query(incident)
                                    .where(Transaction.status == "Dead-lettered", Transaction.replays < 3)
                                    .order_by(Transaction.id).with_for_update(of=Transaction)))
        if not candidates:
            raise HTTPException(409, "No transactions are eligible")
        db.get(Setting, "erp_mode", with_for_update=True).value = "healthy"
        for tx in candidates:
            tx.attempts = 0
            tx.replays += 1
            tx.delivery_token = uid()
            transition(db, tx, "Replayed", "recovery", f"Approved recovery {row.id}")
            db.add(Outbox(transaction_id=tx.id, traceparent=trace_headers().get("traceparent")))
        row.approver = user.username
        row.status = "Executing"
        audit(db, user.username, "recovery_approved_and_enqueued", row.id)
        notify(db, row.requester, "Recovery approved", row.id)
        return recovery_summary(row)


@api.post("/recovery/{identifier}/verify")
def verify(identifier: UUID, user=Depends(require("operate"))):
    with DB.begin() as db:
        row = db.get(Recovery, str(identifier), with_for_update=True)
        if row is None:
            raise HTTPException(404, "Recovery not found")
        if row.status != "Executing":
            raise HTTPException(409, "Recovery is not awaiting verification")
        incident = db.get(Incident, row.signature)
        scope = recovery_scope(db, incident)
        if scope.pending:
            raise HTTPException(409, "Deliveries are still pending")
        if scope.unverified:
            row.status = "Failed"
            row.completed = now()
            audit(db, user.username, "recovery_verification_failed", row.id)
            notify(db, row.requester, "Recovery verification failed", row.id)
            return recovery_summary(row)
        row.status = "Verified"
        row.completed = now()
        audit(db, user.username, "recovery_verified", row.id)
        notify(db, row.requester, "Recovery verified", row.id)
        return recovery_summary(row)


@api.post("/reconciliation", status_code=201)
def reconcile(user=Depends(require("operate"))):
    with DB.begin() as db:
        return reconcile_records(db, user.username)


@api.get("/reconciliation")
def reconciliations(user=Depends(require("view"))):
    with DB() as db:
        return [{"id": row.id, "created": row.created, **row.result} for row in db.scalars(
            select(Reconciliation).order_by(Reconciliation.created.desc()).limit(100))]


class ScheduleChange(BaseModel):
    interval_minutes: int = Field(ge=1, le=10080)
    enabled: bool


def schedule_summary(row):
    return {"enabled": bool(row and row.next_run), "next_run": row.next_run if row else None,
            "interval_minutes": row.interval_minutes if row else None}


@api.get("/reconciliation/schedule")
def reconciliation_schedule(user=Depends(require("view"))):
    with DB() as db:
        return schedule_summary(db.get(ReconciliationSchedule, "global"))


@api.put("/reconciliation/schedule")
def set_reconciliation_schedule(body: ScheduleChange, user=Depends(require("operate"))):
    with DB.begin() as db:
        values = {"owner": user.username, "interval_minutes": body.interval_minutes,
                  "next_run": now() + timedelta(minutes=body.interval_minutes) if body.enabled else None}
        row = db.scalar(insert(ReconciliationSchedule).values(id="global", **values)
                        .on_conflict_do_update(index_elements=[ReconciliationSchedule.id], set_=values)
                        .returning(ReconciliationSchedule))
        audit(db, user.username, "reconciliation_schedule_changed", row.id)
        return schedule_summary(row)


def download(body, filename, media_type="text/plain"):
    return Response(body, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@api.get("/reports/reconciliation/{identifier}")
def reconciliation_report(identifier: UUID, format: Literal["csv", "pdf"] = "csv",
                          user=Depends(require("view"))):
    with DB() as db:
        row = db.get(Reconciliation, str(identifier))
        if row is None:
            raise HTTPException(404, "Reconciliation not found")
        if format == "pdf":
            pdf_buffer = io.BytesIO()
            report = canvas.Canvas(pdf_buffer, pagesize=A4, pageCompression=1)
            report.setTitle("QualiSync Cloud | Inspection Reconciliation")
            report.setFont("Helvetica-Bold", 19)
            report.drawString(44, 782, "Inspection reconciliation")
            report.setFont("Helvetica", 10)
            report.drawString(44, 754, f"Job {row.id}")
            report.drawString(44, 738, f"Generated {row.created.isoformat()}")
            for index, (name, value) in enumerate(row.result.items()):
                y = 700 - index * 22
                report.drawString(44, y, name.replace("_", " ").capitalize())
                report.drawRightString(515, y, "Unavailable" if value is None else str(value))
            report.save()
            return download(pdf_buffer.getvalue(), f"reconciliation-{identifier}.pdf", "application/pdf")
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["metric", "value"])
        writer.writerows(row.result.items())
        return download(buffer.getvalue(), f"reconciliation-{identifier}.csv", "text/csv")


@api.get("/reports/incidents/{identifier}")
def incident_report(identifier: UUID, user=Depends(require("view"))):
    with DB() as db:
        incident = incident_by_id(db, identifier)
        events = db.execute(select(Event, Transaction).join(Transaction, Event.transaction_id == Transaction.id)
                            .join(Impact, Impact.transaction_id == Transaction.id)
                            .where(Impact.signature == incident.signature).order_by(Event.id).limit(1000))
        lines = [f"# {incident.title}", "", f"Incident {incident.id}", f"Factory {incident.factory}",
                 f"Severity {incident.severity}", f"Status {incident.status}",
                 f"Detected {incident.created.isoformat()}", f"Resolved {incident.resolved or 'Pending'}",
                 "", "## Analyst findings", incident.notes or "Findings pending.",
                 "", "## Root cause", incident.root_cause or "Pending confirmation.",
                 "", "## Scoped evidence (up to 1,000 events)"]
        lines.extend(f"- {event.created.isoformat()} | {tx.id} | {event.stage} | "
                     f"{event.status_code or '—'} | {event.detail}" for event, tx in events)
        return download("\n".join(lines), f"rca-{identifier}.md", "text/markdown")


def audit_rows(category=None):
    query = select(Audit)
    if category:
        query = query.where(Audit.category == category)
    with DB() as db:
        return [{"time": row.created, "actor": row.actor, "action": row.action,
                 "target": row.target, "category": row.category} for row in db.scalars(
            query.order_by(Audit.id.desc()).limit(100))]


@api.get("/audit-logs")
def audit_logs(user=Depends(require("audit"))):
    return audit_rows()


@api.get("/security")
def security(user=Depends(require("security"))):
    return audit_rows("security")


@api.get("/runbooks")
def runbooks(search: str = Query("", max_length=100), user=Depends(require("view"))):
    entries = [{"name": path.stem.replace("-", " ").title(), "content": path.read_text(encoding="utf-8")}
               for path in sorted(runbooks_path.glob("*.md"))]
    needle = search.casefold()
    return [entry for entry in entries if needle in entry["name"].casefold() or needle in entry["content"].casefold()]


@api.get("/copilot/{identifier}")
def investigate(identifier: UUID, request: Request, generate: bool = False, user=Depends(require("view"))):
    with DB() as db:
        incident = incident_by_id(db, identifier)
        txs = impact_query(incident).with_only_columns(Transaction.id).subquery()
        events = db.scalars(select(Event).where(Event.transaction_id.in_(select(txs.c.id)),
                                               Event.stage == "Failed").order_by(Event.id.desc()).limit(15))
        evidence = [{"correlation_id": row.transaction_id, "code": row.status_code,
                     "component": row.component, "time": row.created} for row in events]
        cause_hint = incident.signature.rsplit(":", 1)[-1]
        hypothesis = {
            "401": "Check the destination credential and token expiration.",
            "403": "Check which permission the delivery identity requires at the destination.",
            "404": "Compare the accepted record with the destination receipt.",
            "429": "Review the destination request quota and retry cadence.",
            "500": "Review destination logs for a corresponding application failure.",
            "503": "Check destination readiness and review retry backlog.",
            "504": "Compare gateway and destination request duration and dependency latency.",
            "timeout": "Check destination request duration and network availability.",
        }.get(cause_hint, "Compare destination response and stored record.")
        procedure_name = {"403": "gateway-authentication", "404": "missing-inspection", "409": "missing-inspection",
                          "503": "outage-and-timeout", "504": "outage-and-timeout",
                          "timeout": "outage-and-timeout"}.get(cause_hint, "erp-delivery-failure")
    provider_ready = configured_provider() is not None
    analysis = None
    if generate and provider_ready:
        throttle(request, "copilot", 12, 60)
        procedure = (runbooks_path / f"{procedure_name}.md").read_text(encoding="utf-8")
        analysis = draft(evidence, procedure)
    return {"mode": "Deterministic rules", "hypothesis": hypothesis, "evidence": evidence,
                "provider_configured": provider_ready, "provider_draft": analysis,
                "limitation": "The response code supports a hypothesis. Confirm the cause independently.",
                "runbook": procedure_name.replace("-", " ").title(),
                "approval": "Separate requester and approver required for lab replay.",
                "verification": "Compare destination receipts and run reconciliation before resolution."}


@api.get("/services/azure-logs/{name}")
def azure_log_query(name: str, request: Request, user=Depends(require("identity"))):
    if name not in azure_logs.QUERIES:
        raise HTTPException(404, "Unknown Azure query")
    throttle(request, "azure-query", 12, 60)
    try:
        report = azure_logs.query(name)
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        raise HTTPException(502, "Azure Logs unavailable or configuration invalid") from None
    if report is None:
        raise HTTPException(503, "Azure Logs integration is disabled")
    return report


api.include_router(operations_router)
app.include_router(api)
