# Gateway authentication and access denied

Owner: QualiSync Operations  
Version: 1.0  
Last reviewed: 2026-12-10 (repository baseline)

## Scope and preconditions

Use the bundled synthetic lab or an explicitly authorized environment. Record an incident or correlation ID before acting. Read access covers diagnosis. Use the relevant operations, security, integration or deployment permission for changes, and obtain independent approval for scoped replay.

## Symptoms

A factory request returns HTTP 401, an operator request returns HTTP 403, or the Security Operations view records a permission denial.

## Diagnostics

Identify the route, caller type, timestamp and response code. Inspect Security Operations as a Security Analyst and correlate the application action with the incident. Confirm the expected role or factory identity without logging credentials.

## Recovery

A factory owner restores the approved key through the local secret configuration. For operator access, submit a role request and obtain administrator approval. Never grant Administrator to clear a routine denial.

## Escalation

Notify the security owner if the identity is unknown or repeated failures continue after credential verification.

## Verification

Retry one authorized request and confirm the original unauthorized identity still receives its expected denial.

## Version history

- 1.0 — Initial repository procedure.
