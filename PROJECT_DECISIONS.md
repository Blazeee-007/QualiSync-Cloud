# Project decisions

- Run the API, delivery worker and outbox relay as distinct processes over a shared PostgreSQL database. Postgres is the source of truth for delivery state. RabbitMQ transports work and messages may arrive more than once.
- Commit the transaction and its outbox record together. Lease confirmed publications until a worker commits completion or a retry schedule. Republish when a lease expires. A transaction lock and delivery token guard duplicate work, and the ERP enforces correlation and inspection uniqueness.
- Keep failure controls inside the bundled synthetic ERP boundary. Recovery supports an allowlisted workflow with separate requester and approver.
- Treat destination confirmation and reconciliation as separate evidence. Resolving a delivery incident requires verified transactions.
- Store scheduled reconciliation configuration as a single row. Workers lock a due schedule and commit the report and next run together. A schedule stops when its owner loses the operator permission.
- Keep rejected import metadata for investigation and correction at the source. Persist the payload digest, media type, size and receipt time.
- Record deployment evidence from pipeline step outcomes. The CI stack is disposable and deployment records in that database are removed during CI cleanup.
