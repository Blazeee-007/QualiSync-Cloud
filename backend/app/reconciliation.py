from datetime import timedelta

from sqlalchemy import func, select

from .auth import ROLES
from .db import DB, Reconciliation, ReconciliationSchedule, Record, Transaction, User, audit, now


def reconcile_records(db, actor):
    joined = select(Transaction.id.label("source_id"), Transaction.payload.label("source_payload"),
                    Transaction.created.label("received"), Transaction.status.label("delivery_status"),
                    Record.id.label("destination_id"), Record.payload.label("destination_payload")
                    ).join(Record, Record.id == Transaction.id, full=True).subquery()
    result = db.execute(select(
        func.count(joined.c.source_id).label("source"),
        func.count(joined.c.destination_id).label("destination"),
        func.count().filter(joined.c.destination_id.is_(None)).label("missing"),
        func.count().filter(joined.c.source_id.is_(None)).label("unmatched"),
        func.count().filter(joined.c.destination_id.is_not(None),
                            joined.c.delivery_status != "Verified").label("partial"),
        func.count().filter(joined.c.received < now() - timedelta(minutes=5),
                            joined.c.delivery_status != "Verified").label("delayed"),
        func.count().filter(joined.c.source_payload == joined.c.destination_payload).label("matched"),
        func.count().filter(joined.c.source_payload != joined.c.destination_payload).label("mismatched"))).one()
    summary = dict(result._mapping)
    summary["accuracy"] = round(100 * summary["matched"] / summary["source"], 2) if summary["source"] else None
    duplicates = select((func.count() - 1).label("extra")).select_from(Record).group_by(
        Record.inspection_id).having(func.count() > 1).subquery()
    summary["duplicate_destination_records"] = int(
        db.scalar(select(func.coalesce(func.sum(duplicates.c.extra), 0)))
    )
    row = Reconciliation(actor=actor, result=summary)
    db.add(row)
    db.flush()
    audit(db, actor, "reconciliation_completed", row.id)
    return {"id": row.id, "created": row.created, **summary}


def run_due_reconciliation():
    with DB.begin() as db:
        schedule = db.scalar(select(ReconciliationSchedule)
                             .where(ReconciliationSchedule.next_run <= now())
                             .with_for_update(skip_locked=True))
        if schedule is None:
            return
        owner = db.get(User, schedule.owner)
        if not owner or not owner.active or "operate" not in ROLES[owner.role]:
            schedule.next_run = None
            return
        reconcile_records(db, schedule.owner)
        schedule.next_run = now() + timedelta(minutes=schedule.interval_minutes)
