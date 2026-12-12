from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker


def test_sla_alert_routing_and_repeat_checks(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("REDIS_URL", "redis://localhost")
    monkeypatch.setenv("JWT_SECRET", "test-only")
    from app import incident_sla
    from app.db import Audit, Base, Incident, Notification, User

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Incident.__table__, Notification.__table__, Audit.__table__,
    ])
    sessions = sessionmaker(engine)
    checked_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(incident_sla, "DB", sessions)
    monkeypatch.setattr(incident_sla, "now", lambda: checked_at)

    with sessions.begin() as db:
        db.add_all([
            User(username="assigned", password_hash="", role="Cloud Analyst"),
            User(username="manager", password_hash="", role="Operations Manager"),
            User(username="inactive", password_hash="", role="Cloud Analyst", active=False),
            User(username="auditor", password_hash="", role="Read-Only Auditor"),
        ])
        for identifier, assignee, status, age in [
            ("assigned", "assigned", "Detected", 5),
            ("fallback", "inactive", "Detected", 5),
            ("resolved", None, "Resolved", 5),
            ("at-target", None, "Detected", 4),
        ]:
            db.add(Incident(id=identifier, signature=identifier, title=identifier,
                            factory="Alpha", severity="P2", status=status, assignee=assignee,
                            created=checked_at - timedelta(hours=age)))

    incident_sla.notify_incident_sla_breaches()
    incident_sla.notify_incident_sla_breaches()

    with sessions() as db:
        rows = db.execute(select(Notification.target, Notification.recipient)
                          .order_by(Notification.target, Notification.recipient)).all()
        assert rows == [("assigned", "assigned"), ("fallback", "assigned"), ("fallback", "manager")]
        assert db.scalars(select(Audit.target).order_by(Audit.target)).all() == ["assigned", "fallback"]
