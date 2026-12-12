# Missing destination inspection

Owner: QualiSync Operations  
Version: 1.0  
Last reviewed: 2026-12-10 (repository baseline)

## Scope and preconditions

Use the bundled synthetic lab or an explicitly authorized environment. Record an incident or correlation ID before acting. Read access covers diagnosis. Use the relevant operations, security, integration or deployment permission for changes, and obtain independent approval for scoped replay.

## Symptoms

Reconciliation finds missing, partial or mismatched records, or a receipt request returns HTTP 404.

## Diagnostics

Check the source correlation ID, transaction timeline and latest reconciliation counters. Identify whether the destination never stored the payload or an earlier delivery remains in flight.

## Recovery

Allow in-flight work to finish. For an eligible dead letter, request replay and obtain independent approval. Coordinate mismatched records with the integration owner before any data correction.

## Escalation

Escalate persistent receipt mismatches or a failed replay after the allowed attempt limit.

## Verification

Require a matching destination record, verified transaction status and reconciliation evidence before resolving.

## Version history

- 1.0 — Initial repository procedure.
