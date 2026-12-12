# Invalid imports and inspection quarantine

Owner: QualiSync Operations  
Version: 1.0  
Last reviewed: 2026-12-10 (repository baseline)

## Scope and preconditions

Use the bundled synthetic lab or an explicitly authorized environment. Record an incident or correlation ID before acting. Read access covers diagnosis. Use the relevant operations, security, integration or deployment permission for changes, and obtain independent approval for scoped replay.

## Symptoms

Inspection import returns HTTP 422 and quarantine records the digest, format and size.

## Diagnostics

Match the returned time and the sender's digest. Compare required fields, timestamp, factory and machine combination, and file format with the schema. Use only authorized copies of the original payload.

## Recovery

Correct the payload at the source and submit it through approved intake. Preserve the original business identifiers if the system has not accepted that inspection.

## Escalation

Escalate persistent schema incompatibility, unexpected source traffic, or repeated format errors to the integration owner.

## Verification

Verify the corrected record advances from gateway validation to a matching receipt. Keep the quarantine entry for evidence.

## Version history

- 1.0 — Initial repository procedure.
