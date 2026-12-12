import { check, sleep } from "k6";
import http from "k6/http";
import { randomBytes } from "k6/crypto";

const vus = Number(__ENV.VUS || 1);
const records = Number(__ENV.RECORDS || 1000);
const targetRate = Number(__ENV.RPS || 20);
if (!Number.isInteger(vus) || vus < 1 || !Number.isInteger(records) || records < 1
    || !Number.isFinite(targetRate) || targetRate <= 0) {
  throw new Error("Set positive RECORDS, VUS and RPS");
}

export const options = {
  scenarios: {
    imports: { executor: "shared-iterations", vus,
      iterations: records, maxDuration: String(Math.ceil(records / targetRate / 60) + 15) + "m" },
  },
  thresholds: { http_req_failed: ["rate<0.01"], iterations: ["count>=" + records] },
};

function uuid() {
  const bytes = new Uint8Array(randomBytes(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = Array.from(bytes, byte => ("0" + byte.toString(16)).slice(-2)).join("");
  return hex.slice(0,8) + "-" + hex.slice(8,12) + "-" + hex.slice(12,16) +
    "-" + hex.slice(16,20) + "-" + hex.slice(20);
}

export default function () {
  const start = Date.now();
  const payload = {
    correlation_id: uuid(), inspection_id: uuid(), factory: "Alpha", machine: "Alpha-CMM",
    batch_id: "LOAD", product_id: "SHAFT", measured_at: new Date().toISOString(),
    nominal: 25, actual: 25.02, lower: 24.95, upper: 25.05, unit: "mm", temperature: 21,
    equipment_status: "online", operator_reference: "synthetic-load",
  };
  const response = http.post("http://127.0.0.1:8080/api/v1/inspections", JSON.stringify(payload),
    { headers: { "Content-Type": "application/json", "X-Factory-Key": __ENV.FACTORY_KEY } });
  check(response, { "accepted by gateway": result => result.status === 202 });
  sleep(Math.max(0, vus / targetRate - (Date.now() - start) / 1000));
}
