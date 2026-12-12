# ERP delivery failure

Owner: Integration Operations  
Version: 1  
Review: Initial repository revision

## Symptoms and scope

An inspection worker receives 401, 403, 404, 429, 5xx or a timeout from the simulated ERP. Open the incident and use its factory and correlation IDs to scope the affected records.

## Diagnosis

1. Check destination readiness and transaction timelines.
2. For 401 or 403, confirm whether the lab is simulating expired credentials. In an authorized external environment, compare credential validity, audience and permissions with the destination owner.
3. For 404 after an accepted delivery, compare the source inspection with the destination receipt.
4. For 429, inspect the quota and retry cadence. For 5xx or timeout, inspect request duration and ERP readiness.
5. Record observed codes and confirmed causes separately in the incident notes.

## Recovery and verification

A Cloud Analyst requests replay of dead-lettered inspections. An Operations Manager approves the request from a separate account. The approval resets the lab ERP to healthy and enqueues scoped records. Check for a Verified stage, verify the recovery request, and compare source and destination counts in reconciliation. Escalate to Integration Operations if verification fails or additional records accumulate.
