import hmac
import os
import time
from uuid import UUID

from fastapi import FastAPI, Header, HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.db import DB, Record, Setting
from app.telemetry import trace_request

app = FastAPI(title="Simulated industrial ERP")
token = os.environ["ERP_TOKEN"]


@app.middleware("http")
async def instrument(request, call_next):
    return await trace_request("qualisync-erp", request, call_next)


def authorized(db, authorization):
    if not authorization or not hmac.compare_digest(authorization, "Bearer " + token):
        raise HTTPException(401, "Invalid ERP credentials")
    mode = simulation_mode(db)
    if mode == "auth":
        raise HTTPException(401, "Simulated ERP credential expiration")
    if mode == "outage":
        raise HTTPException(503, "Simulated ERP outage")
    if mode == "timeout":
        time.sleep(6)
    if mode == "server":
        raise HTTPException(500, "Simulated application failure")
    if mode == "rate":
        raise HTTPException(429, "Simulated rate limit")


def simulation_mode(db):
    if os.environ.get("SIMULATION_ENABLED") != "true":
        return "healthy"
    return db.get(Setting, "erp_mode").value


@app.put("/inspections/{correlation_id}")
def receive(correlation_id: UUID, record: dict, authorization: str | None = Header(None)):
    identifier = str(correlation_id)
    if record.get("correlation_id") != identifier or not isinstance(record.get("inspection_id"), str):
        raise HTTPException(422, "Record identifiers are required")
    with DB.begin() as db:
        authorized(db, authorization)
        if simulation_mode(db) == "dropped":
            return {"accepted": True}
        db.execute(insert(Record).values(id=identifier, inspection_id=record["inspection_id"],
                                         payload=record).on_conflict_do_nothing())
        saved = db.get(Record, identifier)
        if saved is None or saved.payload != record:
            raise HTTPException(409, "Conflicting inspection record")
    return {"accepted": True}


@app.get("/inspections/{correlation_id}")
def receipt(correlation_id: UUID, authorization: str | None = Header(None)):
    with DB() as db:
        authorized(db, authorization)
        record = db.get(Record, str(correlation_id))
        if record is None:
            raise HTTPException(404, "Receipt missing")
        return record.payload


@app.get("/odata/QualityInspections")
def list_inspections(authorization: str | None = Header(None)):
    with DB() as db:
        authorized(db, authorization)
        return {"value": [row.payload for row in db.scalars(select(Record).order_by(Record.id).limit(100))]}


def summarize_manufacturing(db, key):
    product = Record.payload["product_id"].as_string()
    group = Record.payload[key].as_string()
    quality = Record.payload["quality_result"].as_string()
    return db.execute(select(group.label("identifier"), product.label("product_id"),
                             func.count().label("inspected"),
                             func.count().filter(quality == "PASS").label("accepted"),
                             func.count().filter(quality == "FAIL").label("rejected"))
                      .group_by(group, product).order_by(group, product).limit(100))


@app.get("/odata/ManufacturingBatches")
@app.get("/odata/ProductionOrders")
def list_batches(authorization: str | None = Header(None)):
    with DB() as db:
        authorized(db, authorization)
        return {"value": [{"batch_id": row.identifier, "production_order": "SIM-" + row.identifier,
                           "product_id": row.product_id, "inspected": row.inspected,
                           "accepted": row.accepted, "rejected": row.rejected}
                          for row in summarize_manufacturing(db, "batch_id")]}


@app.get("/odata/Materials")
@app.get("/odata/Inventory")
def list_materials(authorization: str | None = Header(None)):
    with DB() as db:
        authorized(db, authorization)
        return {"value": [{"material_id": row.product_id, "inspected_quantity": row.inspected,
                           "quality_released_quantity": row.accepted, "rejected_quantity": row.rejected}
                          for row in summarize_manufacturing(db, "product_id")]}


@app.get("/health")
def health():
    with DB() as db:
        authorized(db, "Bearer " + token)
    return {"status": "healthy"}
