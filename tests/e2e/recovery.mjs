import assert from "node:assert/strict";
import { createHash, createHmac, randomUUID } from "node:crypto";

const base = process.env.QUALISYNC_URL || "http://127.0.0.1:8080";
const prefix = "/api/v1";
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));

async function request(path, { expected = 200, token, method = "GET", body, factoryKey } = {}) {
  const headers = {};
  if (token) headers.Authorization = "Bearer " + token;
  if (factoryKey) headers["X-Factory-Key"] = factoryKey;
  if (body) headers["Content-Type"] = "application/json";
  const response = await fetch(base + prefix + path, {
    headers, method, body: body && JSON.stringify(body), signal: AbortSignal.timeout(8000),
  });
  assert.equal(response.status, expected, method + " " + path);
  return response.headers.get("content-type")?.includes("application/json")
    ? response.json() : response.text();
}

async function wait(read, ready, description) {
  const end = Date.now() + 60000;
  while (Date.now() < end) {
    const result = await read();
    if (ready(result)) return result;
    await delay(600);
  }
  throw new Error("Timed out waiting for " + description);
}

async function login(username) {
  const password = process.env["BOOTSTRAP_" + username.toUpperCase() + "_PASSWORD"];
  assert.ok(password, "Missing bootstrap credentials for " + username);
  return request("/auth/login", { method: "POST", body: { username, password } });
}

const analyst = (await login("analyst")).access_token;
const manager = (await login("manager")).access_token;
const security = (await login("security")).access_token;
const admin = (await login("admin")).access_token;
const originalAuditor = await login("auditor");
const rotatedAuditor = await request("/auth/refresh", {
  method: "POST", body: { refresh_token: originalAuditor.refresh_token },
});
await request("/auth/refresh", {
  expected: 401, method: "POST", body: { refresh_token: originalAuditor.refresh_token },
});

await request("/auth/me", { token: originalAuditor.access_token, expected: 401 });
await request("/users", { token: rotatedAuditor.access_token, expected: 403 });
await request("/integrations", {
  token: rotatedAuditor.access_token, method: "PATCH", expected: 403, body: { enabled: false },
});
await request("/reconciliation/schedule", {
  token: rotatedAuditor.access_token, method: "PUT", expected: 403,
  body: { enabled: true, interval_minutes: 60 },
});
const access = await request("/access-requests", {
  token: rotatedAuditor.access_token, method: "POST", expected: 201,
  body: { role: "Cloud Analyst", reason: "Smoke test of the role approval workflow" },
});
const decision = "/access-requests/" + access.id + "/decision";
await request(decision, { token: rotatedAuditor.access_token, method: "POST", expected: 403,
  body: { decision: "Approved" } });
assert.equal((await request(decision, { token: admin, method: "POST", body: { decision: "Denied" } })).status, "Denied");

const configure = body => request("/simulation", { method: "PATCH", token: analyst, body });
const reconciliation = () => request("/reconciliation", { method: "POST", token: analyst, expected: 201 });
const correlation = randomUUID();
const record = {
  correlation_id: correlation, inspection_id: randomUUID(), factory: "Alpha", machine: "Alpha-CMM",
  batch_id: "E2E", product_id: "SHAFT", measured_at: new Date().toISOString(),
  nominal: 25, actual: 25.02, lower: 24.95, upper: 25.05, unit: "mm",
  temperature: 21, equipment_status: "online", operator_reference: "synthetic-e2e",
};
const inspection = body => request("/inspections", {
  method: "POST", expected: 202, factoryKey: process.env.FACTORY_KEY, body,
});
const getTx = () => request("/transactions/" + correlation, { token: analyst });

await configure({ state: "stopped", erp_mode: "auth", relay_paused: true });
try {
  const malformed = JSON.stringify({ correlation_id: correlation });
  const rejected = await fetch(base + prefix + "/inspections/import", {
    method: "POST", body: malformed,
    headers: { "X-Factory-Key": process.env.FACTORY_KEY, "Content-Type": "application/json" },
    signal: AbortSignal.timeout(8000),
  });
  assert.equal(rejected.status, 422);
  const quarantine = await request("/inspections/quarantine", { token: analyst });
  assert.ok(quarantine.some(row => row.digest === createHash("sha256").update(malformed).digest("hex")));
  await request("/inspections/quarantine", { token: rotatedAuditor.access_token, expected: 403 });
  assert.equal((await inspection(record)).duplicate, false);
  assert.equal((await inspection(record)).duplicate, true);
  const soap = '<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"><s:Body><inspection>'
    + Object.entries(record).map(([field, value]) => '<' + field + '>' + value + '</' + field + '>').join("")
    + "</inspection></s:Body></s:Envelope>";
  const imported = await fetch(base + prefix + "/inspections/import", {
    method: "POST", body: soap,
    headers: { "X-Factory-Key": process.env.FACTORY_KEY, "Content-Type": "application/soap+xml" },
    signal: AbortSignal.timeout(8000),
  });
  assert.equal(imported.status, 202);
  assert.equal((await imported.json()).duplicate, true);
  if (process.env.INSPECTION_WEBHOOK_SECRET) {
    const payload = JSON.stringify(record);
    const timestamp = String(Math.floor(Date.now() / 1000));
    const signature = createHmac("sha256", process.env.INSPECTION_WEBHOOK_SECRET)
      .update(timestamp + "." + payload).digest("hex");
    const webhook = async (body) => fetch(base + prefix + "/inspections/webhook", {
      method: "POST", body,
      headers: { "Content-Type": "application/json", "X-Inspection-Timestamp": timestamp,
        "X-Inspection-Signature": signature },
      signal: AbortSignal.timeout(8000),
    });
    assert.equal((await webhook(payload + " ")).status, 401);
    const accepted = await webhook(payload);
    assert.equal(accepted.status, 202);
    assert.equal((await accepted.json()).duplicate, true);
  }
  assert.equal((await getTx()).status, "Queued");
  assert.ok((await request("/queues", { token: analyst })).unpublished_outbox >= 1);
  await configure({ relay_paused: false });
  const dead = await wait(getTx, value => value.status === "Dead-lettered", "dead letter");
  assert.ok(dead.timeline.some(event => event.stage === "Failed" && event.code === 401));
  assert.ok((await reconciliation()).missing >= 1);
  const incidents = await request("/incidents", { token: analyst });
  const incident = incidents.find(row => row.factory === "Alpha" && row.title.includes("401"));
  assert.ok(incident);
  const incidentPath = "/incidents/" + incident.id;
  const details = await request(incidentPath, { token: analyst });
  assert.ok(details.transactions.some(row => row.correlation_id === correlation));
  const evidence = await request("/copilot/" + incident.id, { token: analyst });
  assert.ok(evidence.evidence.some(row => row.correlation_id === correlation && row.code === 401));
  for (const status of ["Acknowledged", "Investigating", "Mitigating", "Monitoring"]) {
    await request(incidentPath, { token: analyst, method: "PATCH", body: { status } });
  }
  await request(incidentPath, { token: analyst, method: "PATCH", expected: 409, body: { status: "Resolved" } });
  const recovery = await request("/recovery", {
    token: analyst, method: "POST", expected: 201, body: { incident_id: incident.id },
  });
  const recoveryPath = "/recovery/" + recovery.id;
  const managerInbox = await request("/notifications", { token: manager });
  const approvalNotice = managerInbox.find(row => row.target === recovery.id);
  assert.ok(approvalNotice);
  const noticePath = "/notifications/" + approvalNotice.id + "/read";
  await request(noticePath, { token: analyst, method: "POST", expected: 404 });
  assert.ok((await request(noticePath, { token: manager, method: "POST" })).read_at);
  await request(recoveryPath + "/approve", { token: analyst, method: "POST", expected: 403 });
  await request(recoveryPath + "/approve", { token: manager, method: "POST" });
  const delivered = await wait(getTx, value => value.status === "Verified", "verified receipt");
  assert.ok(delivered.timeline.some(event => event.stage === "Replayed"));
  assert.equal((await request(recoveryPath + "/verify", { token: analyst, method: "POST" })).status, "Verified");
  assert.ok((await request("/notifications", { token: analyst }))
    .some(row => row.target === recovery.id && row.event === "Recovery verified"));
  const result = await reconciliation();
  assert.equal(result.missing, 0);
  assert.equal(result.duplicate_destination_records, 0);
  assert.equal(result.matched, result.source);
  const pdf = await fetch(base + prefix + "/reports/reconciliation/" + result.id + "?format=pdf", {
    headers: { Authorization: "Bearer " + analyst }, signal: AbortSignal.timeout(8000),
  });
  assert.equal(pdf.status, 200);
  assert.equal(pdf.headers.get("Content-Type"), "application/pdf");
  assert.equal(Buffer.from(await pdf.arrayBuffer()).subarray(0, 5).toString(), "%PDF-");
  await request(incidentPath, { token: analyst, method: "PATCH", body: { status: "Resolved" } });
  assert.match(await request("/reports/incidents/" + incident.id, { token: analyst }), new RegExp(correlation));
  const audit = await request("/audit-logs", { token: manager });
  assert.ok(audit.some(row => row.target === recovery.id && row.action === "recovery_approved_and_enqueued"));
  const securityEvents = await request("/security", { token: security });
  assert.ok(securityEvents.some(row => row.target === correlation && row.action === "erp_delivery_failed"));
  console.log("Passed delivery, reconciliation, recovery, security, audit and direct authorization checks.");
} finally {
  await configure({ state: "stopped", erp_mode: "healthy", relay_paused: false });
}
