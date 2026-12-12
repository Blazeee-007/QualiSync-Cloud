import os
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="Requires the Compose database")
def test_confirmed_delivery_survives_worker_rollback(monkeypatch):
    from app.db import Base, Outbox, Transaction, now, uid
    from workers import tasks

    schema = "outbox_test_" + uid().replace("-", "")
    engine = create_engine(os.environ["DATABASE_URL"], connect_args={"options": f"-csearch_path={schema}"})
    sessions = sessionmaker(engine, expire_on_commit=False)
    identifier, token = uid(), uid()
    payload = {"correlation_id": identifier, "inspection_id": uid()}
    sent = []
    client = httpx.Client

    def fake_erp(request):
        return httpx.Response(200, json=payload, request=request)

    def fake_client(**kwargs):
        return client(transport=httpx.MockTransport(fake_erp), **kwargs)

    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(f"CREATE SCHEMA {schema}")
            Base.metadata.create_all(connection)
        with sessions.begin() as db:
            db.add(Transaction(id=identifier, inspection_id=payload["inspection_id"], payload=payload,
                               status="Queued", machine="Alpha-CMM", factory="Alpha", delivery_token=token))
            db.flush()
            db.add(Outbox(transaction_id=identifier))
        monkeypatch.setattr(tasks, "DB", sessions)
        monkeypatch.setattr(tasks, "circuit_open", lambda: False)
        monkeypatch.setattr(tasks, "record_circuit_sample", lambda *, failed: None)
        monkeypatch.setattr(tasks.deliver, "apply_async", lambda *, args, headers, retry: sent.append(args))
        monkeypatch.setattr(tasks.httpx, "Client", fake_client)
        assert tasks.publish_next()
        assert not tasks.publish_next()

        original_transition = tasks.transition

        def fail_verification(db, tx, stage, *args, **kwargs):
            if stage == "Verified":
                raise OperationalError(None, None, RuntimeError("Test database fault"))
            original_transition(db, tx, stage, *args, **kwargs)

        with monkeypatch.context() as fault:
            fault.setattr(tasks, "transition", fail_verification)
            with pytest.raises(OperationalError):
                tasks.deliver.run(*sent[0])
        with sessions.begin() as db:
            assert db.get(Transaction, identifier).status == "Queued"
            outbox = db.scalar(select(Outbox))
            assert outbox.lease_until > now()
            outbox.lease_until = now() - timedelta(seconds=1)

        assert tasks.publish_next()
        assert sent == [[identifier, token], [identifier, token]]
        for message in sent:
            tasks.deliver.run(*message)
        with sessions() as db:
            tx = db.get(Transaction, identifier)
            assert tx.status == "Verified"
            assert tx.attempts == 1
            assert db.scalar(select(func.count()).select_from(Outbox)) == 0
    finally:
        with engine.begin() as connection:
            Base.metadata.drop_all(connection)
            connection.exec_driver_sql(f"DROP SCHEMA IF EXISTS {schema}")
        engine.dispose()
