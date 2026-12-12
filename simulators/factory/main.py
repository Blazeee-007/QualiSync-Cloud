import logging
import os
import random
import time

import httpx

from app.db import now, uid
from app.industrial import EQUIPMENT, FACTORIES


def sample(factory):
    actual = round(random.gauss(25, 0.04), 4)
    return {
        "correlation_id": uid(), "inspection_id": uid(), "factory": factory,
        "machine": f"{factory}-{random.choice(EQUIPMENT)}",
        "batch_id": f"{factory}-{now():%Y%m%d%H}", "product_id": "SHAFT-25",
        "measured_at": now().isoformat(), "nominal": 25.0, "actual": actual,
        "lower": 24.95, "upper": 25.05, "unit": "mm",
        "temperature": round(random.uniform(19, 24), 2),
        "equipment_status": "online", "operator_reference": "synthetic-operator",
    }


def run():
    headers = {"X-Factory-Key": os.environ["FACTORY_KEY"]}
    with httpx.Client(base_url=os.environ["API_URL"], headers=headers, timeout=5) as client:
        while True:
            interval = 2
            try:
                config = client.get("/api/v1/simulation/config")
                config.raise_for_status()
                settings = config.json()
                if settings["state"] == "running":
                    mode = settings["factory_mode"]
                    rates = {"normal": settings["rate"], "duplicate": min(settings["rate"], 4)}
                    interval = 1 / rates[mode] if mode in rates else 2
                    for factory in FACTORIES:
                        send_sample(client, factory, mode)
            except httpx.HTTPError:
                logging.warning('{"event":"factory_gateway_delivery_failed"}')
            time.sleep(interval)


def send_sample(client, factory, mode):
    if mode in {"invalid_json", "invalid_xml"}:
        payload, media_type = ("{", "application/json") if mode == "invalid_json" else (
            "<inspection>", "application/xml")
        response = client.post("/api/v1/inspections/import", content=payload,
                               headers={"Content-Type": media_type})
        if response.status_code != 422:
            response.raise_for_status()
        return

    payload = sample(factory)
    headers = {"X-Factory-Key": "synthetic-invalid-key"} if mode == "invalid_key" else {}
    response = client.post("/api/v1/inspections", json=payload, headers=headers)
    if mode == "invalid_key" and response.status_code == 401:
        return
    response.raise_for_status()
    if mode == "duplicate":
        client.post("/api/v1/inspections", json=payload).raise_for_status()


if __name__ == "__main__":
    run()
