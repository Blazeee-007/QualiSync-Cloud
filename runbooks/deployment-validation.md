# Failed deployment validation

Owner: QualiSync Operations  
Version: 1.0  
Last reviewed: 2026-12-10 (repository baseline)

## Scope and preconditions

Use the bundled synthetic lab or an explicitly authorized environment. Record an incident or correlation ID before acting. Read access covers diagnosis. Use the relevant operations, security, integration or deployment permission for changes, and obtain independent approval for scoped replay.

## Symptoms

Deployment History shows a recorded failed validation or the new lab stack fails readiness.

## Diagnostics

Inspect the pipeline run, commit, affected check and the container logs. Verify that migrations finished and application, database and queue dependencies are ready.

## Recovery

Use the documented deployment operator workflow to correct the change or restore the last approved release. Confirm migration compatibility before rolling back an image.

## Escalation

Escalate to the release or database owner when restoring the previous image would require a schema change.

## Verification

Repeat readiness, backend and recovery smoke checks and retain the validation result with the correct commit.

## Version history

- 1.0 — Initial repository procedure.
