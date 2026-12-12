"""Seed or remove a single synthetic incident for the browser SLA check."""

import sys
from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete

from app.db import Audit, DB, Incident, Notification, now

action, raw_id = sys.argv[1:]
identifier = str(UUID(raw_id))
signature = f"browser-sla:{identifier}"

with DB.begin() as db:
    if action == "seed":
        db.add(Incident(id=identifier, signature=signature, title="SLA browser verification",
                        severity="P1", factory="Alpha", assignee="analyst",
                        created=now() - timedelta(hours=2)))
    elif action == "cleanup":
        incident = db.get(Incident, signature, with_for_update=True)
        if incident:
            db.execute(delete(Notification).where(Notification.target == identifier))
            db.execute(delete(Audit).where(Audit.target == identifier))
            db.delete(incident)
    else:
        raise ValueError(f"Unknown fixture action: {action}")
