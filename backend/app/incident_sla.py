from datetime import timedelta

from sqlalchemy import and_, or_, select

from .auth import ROLES
from .db import DB, Incident, User, audit, now
from .operations import notify

SLA_TARGETS = {
    "P1": timedelta(hours=1),
    "P2": timedelta(hours=4),
    "P3": timedelta(hours=24),
    "P4": timedelta(hours=72),
}


def notify_incident_sla_breaches():
    operator_roles = [role for role, permissions in ROLES.items() if "operate" in permissions]
    with DB.begin() as db:
        operators = list(db.scalars(select(User.username).where(
            User.active.is_(True), User.role.in_(operator_roles)
        )))
        if not operators:
            return

        checked_at = now()
        overdue = or_(*(and_(Incident.severity == severity, Incident.created < checked_at - target)
                        for severity, target in SLA_TARGETS.items()))
        incidents = db.scalars(select(Incident).where(
            Incident.status.not_in(("Resolved", "Closed")),
            Incident.sla_notified_at.is_(None),
            overdue,
        ).order_by(Incident.created, Incident.signature).limit(100).with_for_update(skip_locked=True))

        for incident in incidents:
            recipients = [incident.assignee] if incident.assignee in operators else operators
            for recipient in recipients:
                notify(db, recipient, "Incident SLA breached", incident.id)
            incident.sla_notified_at = checked_at
            audit(db, "worker", "incident_sla_breached", incident.id)
