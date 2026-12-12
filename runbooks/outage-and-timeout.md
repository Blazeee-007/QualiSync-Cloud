# Destination outage and network timeout

Owner: QualiSync Operations  
Version: 1.0  
Last reviewed: 2026-12-10 (repository baseline)

## Scope and preconditions

Use the bundled synthetic lab or an explicitly authorized environment. Record an incident or correlation ID before acting. Read access covers diagnosis. Use the relevant operations, security, integration or deployment permission for changes, and obtain independent approval for scoped replay.

## Symptoms

Delivery shows HTTP 503, HTTP 504, or a request timeout; retries or queued work rise.

## Diagnostics

Check Service Health and the affected transaction timelines. Compare times and service states. Determine whether the ERP accepted the inspection before the timeout by checking the receipt and reconciliation.

## Recovery

Restore the isolated simulator or obtain destination-owner approval for its restoration. Let automatic transient retries continue. Request approved replay for dead-lettered work.

## Escalation

Escalate to the integration owner when the destination remains unhealthy past the incident target or a successful response has no receipt.

## Verification

Confirm healthy dependency checks, decreasing pending counts and matching persisted ERP records before resolving the incident.

## Version history

- 1.0 — Initial repository procedure.
