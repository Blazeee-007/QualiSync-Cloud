# Queue backlog and database connectivity

Owner: QualiSync Operations  
Version: 1.0  
Last reviewed: 2026-12-10 (repository baseline)

## Scope and preconditions

Use the bundled synthetic lab or an explicitly authorized environment. Record an incident or correlation ID before acting. Read access covers diagnosis. Use the relevant operations, security, integration or deployment permission for changes, and obtain independent approval for scoped replay.

## Symptoms

The outbox count rises, PostgreSQL readiness fails, or the processing worker heartbeat disappears.

## Diagnostics

Compare published and unpublished counts. Check Docker Compose service status and review relay and migration logs. Separate a stopped relay from an unavailable broker, database or worker.

## Recovery

Resume publishing if the simulation relay was paused. Restore the failed lab dependency through the approved local workflow. Give leased work time to become eligible for redelivery.

## Escalation

Escalate to the database or queue owner if the dependency cannot recover without data loss or the backlog remains after processing resumes.

## Verification

Confirm health, visible stage transitions, declining backlog and one destination record per inspection.

## Version history

- 1.0 — Initial repository procedure.
