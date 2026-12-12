import json
import logging
import os
import random
import time
from datetime import timedelta

import httpx
from celery import Celery
from kombu import Queue
from opentelemetry.trace import SpanKind
from redis import Redis, RedisError
from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.db import DB, Impact, Incident, Outbox, Setting, Transaction, audit, now, transition, uid
from app.incident_sla import notify_incident_sla_breaches
from app.reconciliation import run_due_reconciliation
from app.telemetry import propagator, trace_headers, tracer

logger = logging.getLogger(__name__)
celery = Celery("qualisync", broker=os.environ["BROKER_URL"])
celery.conf.update(
    task_queues=(Queue("processing", durable=True), Queue("maintenance", durable=True)),
    task_default_queue="processing",
    task_default_delivery_mode="persistent",
    broker_transport_options={"confirm_publish": True},
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=35,
    task_time_limit=45,
)
cache = Redis.from_url(os.environ["REDIS_URL"], socket_connect_timeout=2, socket_timeout=2)
erp_url = os.environ["ERP_URL"]
erp_headers = {"Authorization": "Bearer " + os.environ["ERP_TOKEN"]}
PUBLICATION_LEASE = timedelta(minutes=5)
CIRCUIT_KEY = "erp:circuit:open"
FAILURE_KEY = "erp:circuit:failures"


@celery.task(name="qualisync.worker.heartbeat")
def heartbeat():
    cache.set("worker:heartbeat", "available", ex=30)


@celery.task(name="qualisync.worker.reconcile")
def reconcile_scheduled():
    run_due_reconciliation()


@celery.task(name="qualisync.worker.check_incident_slas")
def check_incident_slas():
    notify_incident_sla_breaches()


def register_failure(db, tx, code):
    signature = f"erp:{tx.factory}:{code or 'timeout'}"
    title = f"Simulated ERP delivery failure ({code or 'timeout'})"
    db.execute(insert(Incident).values(signature=signature, title=title, factory=tx.factory,
                                        severity="P2").on_conflict_do_nothing())
    incident = db.get(Incident, signature, with_for_update=True)
    if incident.status in {"Resolved", "Closed"}:
        incident.status = "Detected"
        incident.created = now()
        incident.resolved = None
        incident.notes = ""
        incident.root_cause = None
        incident.sla_notified_at = None
    db.execute(insert(Impact).values(signature=signature, transaction_id=tx.id)
               .on_conflict_do_nothing())
    audit(db, "worker", "erp_delivery_failed", tx.id, "security" if code in {401, 403} else "operations")


def defer_delivery(db, tx, seconds, *, rotate_token):
    if rotate_token:
        tx.delivery_token = uid()
    available = now() + timedelta(seconds=seconds)
    db.execute(insert(Outbox).values(transaction_id=tx.id, available=available,
                                    traceparent=trace_headers().get("traceparent"))
               .on_conflict_do_update(index_elements=[Outbox.transaction_id],
                                      set_={"available": available, "lease_until": None}))


def circuit_open():
    try:
        return bool(cache.exists(CIRCUIT_KEY))
    except RedisError:
        return False


def record_circuit_sample(failed):
    try:
        if not failed:
            cache.delete(FAILURE_KEY)
            return
        with cache.pipeline() as pipe:
            pipe.incr(FAILURE_KEY)
            pipe.expire(FAILURE_KEY, 60)
            count, _ = pipe.execute()
        if count >= 3:
            cache.set(CIRCUIT_KEY, "open", ex=30, nx=True)
    except RedisError:
        logger.warning('{"event":"delivery_circuit_cache_unavailable"}')


@celery.task(bind=True, name="qualisync.worker.deliver")
def deliver(task, transaction_id, delivery_token):
    context = propagator.extract(task.request.headers or {})
    with tracer("qualisync-worker").start_as_current_span("process inspection", context=context,
                                                         kind=SpanKind.CONSUMER) as span:
        span.set_attribute("qualisync.correlation_id", transaction_id)
        process_inspection(transaction_id, delivery_token)


def process_inspection(transaction_id, delivery_token):
    with DB.begin() as db:
        tx = db.get(Transaction, transaction_id, with_for_update=True)
        if tx is None or tx.delivery_token != delivery_token or tx.status not in {"Queued", "Retrying", "Replayed"}:
            return
        if circuit_open():
            defer_delivery(db, tx, 30 + random.uniform(0, 5), rotate_token=True)
            return
        tx.attempts += 1
        transition(db, tx, "Processing", "worker", f"Attempt {tx.attempts}")
        code = None
        started = time.monotonic()
        try:
            headers = {**erp_headers, **trace_headers()}
            with httpx.Client(base_url=erp_url, headers=headers, timeout=4) as client:
                response = client.put(f"/inspections/{tx.id}", json=tx.payload)
                code = response.status_code
                response.raise_for_status()
                transition(db, tx, "Delivered", "erp", status_code=code)
                receipt = client.get(f"/inspections/{tx.id}")
                code = receipt.status_code
                receipt.raise_for_status()
                if receipt.json() != tx.payload:
                    code = 409
                    raise ValueError("Receipt mismatch")
                transition(db, tx, "Verified", "worker",
                           f"Destination matched source in {round((time.monotonic()-started)*1000)} ms",
                           code)
                db.execute(delete(Outbox).where(Outbox.transaction_id == tx.id))
                record_circuit_sample(failed=False)
                return
        except httpx.RequestError:
            code = None
        except (ValueError, httpx.HTTPStatusError):
            pass
        transition(db, tx, "Failed", "worker", "Destination delivery or verification failed", code)
        register_failure(db, tx, code)
        max_attempts = int(db.get(Setting, "integration_max_attempts").value)
        transient = code is None or code in {408, 429} or code >= 500
        if transient:
            record_circuit_sample(failed=True)
        if tx.attempts < max_attempts and transient:
            transition(db, tx, "Retrying", "worker", status_code=code)
            defer_delivery(db, tx, 2 ** tx.attempts + random.uniform(0, 1), rotate_token=True)
        else:
            transition(db, tx, "Dead-lettered", "worker", status_code=code)
            db.execute(delete(Outbox).where(Outbox.transaction_id == tx.id))
        logger.warning(json.dumps({"event": "delivery_failed", "correlation_id": tx.id,
                                   "status_code": code, "attempt": tx.attempts}))


def publish_next():
    with DB.begin() as db:
        pause = db.get(Setting, "relay_paused")
        if os.environ.get("SIMULATION_ENABLED") == "true" and pause and pause.value == "true":
            return False
        current = now()
        message = db.scalar(
            select(Outbox).where(Outbox.available <= current,
                                 or_(Outbox.lease_until.is_(None), Outbox.lease_until <= current))
            .order_by(Outbox.available, Outbox.id).limit(1).with_for_update(skip_locked=True)
        )
        if message is None:
            return False
        tx = db.get(Transaction, message.transaction_id)
        carrier = {"traceparent": message.traceparent} if message.traceparent else {}
        context = propagator.extract(carrier)
        with tracer("qualisync-relay").start_as_current_span("publish inspection", context=context,
                                                            kind=SpanKind.PRODUCER) as span:
            span.set_attribute("qualisync.correlation_id", tx.id)
            deliver.apply_async(args=[tx.id, tx.delivery_token], headers=trace_headers(), retry=False)
        message.lease_until = now() + PUBLICATION_LEASE
        return True


def relay():
    next_heartbeat = 0
    next_maintenance = 0
    while True:
        try:
            if time.monotonic() >= next_heartbeat:
                heartbeat.apply_async(expires=15, retry=False, queue="maintenance")
                next_heartbeat = time.monotonic() + 10
            if time.monotonic() >= next_maintenance:
                reconcile_scheduled.apply_async(expires=30, retry=False, queue="maintenance")
                check_incident_slas.apply_async(expires=30, retry=False, queue="maintenance")
                next_maintenance = time.monotonic() + 30
            if publish_next():
                continue
        except Exception:
            logger.error(json.dumps({"event": "outbox_relay_unavailable"}))
        time.sleep(0.5)


if __name__ == "__main__":
    relay()
