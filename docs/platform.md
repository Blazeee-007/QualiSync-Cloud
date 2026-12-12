# Platform guide

## Components and data ownership

The React console uses TanStack Query and authenticated server-sent events. FastAPI handles validation, permissions and operational APIs. PostgreSQL owns delivery, reconciliation and audit evidence. Redis implements rate limits and the worker heartbeat. RabbitMQ transports Celery work. The factory and ERP simulators run in separate processes. Alembic applies schema changes before the other application containers start.

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : owns
    USERS ||--o{ ACCESS_REQUESTS : requests
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ DEPLOYMENTS : records
    USERS ||--o{ RECONCILIATION_JOBS : initiates
    TRANSACTIONS ||--o{ TRANSACTION_EVENTS : records
    TRANSACTIONS ||--o| OUTBOX : publishes
    TRANSACTIONS ||--o{ INCIDENT_TRANSACTIONS : affects
    INCIDENTS ||--o{ INCIDENT_TRANSACTIONS : groups
    INCIDENTS ||--o{ RECOVERY_REQUESTS : scopes
    TRANSACTIONS ||--o| ERP_INSPECTIONS : correlates_without_foreign_key
```

The ERP can hold unmatched records, which is why its correlation to source transactions has no foreign key. The shared database keeps the local simulation affordable. Production reconciliation would read the authorized destination through a separately secured adapter.

## Roles

All six roles can view the core console and submit a request for an eligible role change. A reviewed approval revokes the target account's sessions. Administrator is excluded from self-service requests.

| Local account | Role | Additional permissions |
| --- | --- | --- |
| `admin` | Administrator | Identity review, integration configuration, security, audit, operate, request and approve recovery |
| `analyst` | Cloud Analyst | Operate the lab, investigate incidents and request recovery |
| `integration` | Integration Engineer | Configure delivery policy, operate and request recovery |
| `security` | Security Analyst | Security events and audit |
| `manager` | Operations Manager | Operate, approve recovery and read audit |
| `auditor` | Read-Only Auditor | Read audit |

Operate also permits incident transitions, reconciliation, quarantine review and recovery verification. The recovery requester and approver must be different people.

## Key API workflows

Use the interactive OpenAPI reference at `/docs`. Sign in through `POST /api/v1/auth/login` with a username and password and send the issued access token as an Authorization bearer header. Factory uploads use `X-Factory-Key`.

| Route | Purpose |
| --- | --- |
| `POST /api/v1/inspections` | Accept an inspection and return its correlation ID |
| `POST /api/v1/inspections/import` | Import one JSON, CSV, flat XML or SOAP 1.2 inspection |
| `POST /api/v1/inspections/webhook` | Import a signed JSON inspection when configured |
| `GET /api/v1/transactions?factory=Alpha&limit=50` | Find a source record and open its correlated timeline |
| `GET /api/v1/alerts` | Review active delivery incidents |
| `PATCH /api/v1/incidents/{id}/triage` | Assign an operator, set severity or record a confirmed root cause |
| `POST /api/v1/recovery` | Request lab replay for one incident |
| `POST /api/v1/recovery/{id}/approve` | Approve and queue replay under an independent identity |
| `POST /api/v1/recovery/{id}/verify` | Verify status and compare scoped destination records |
| `POST /api/v1/reconciliation` | Record a source-to-destination comparison |
| `GET /api/v1/notifications` | Read the authenticated user's inbox |
| `GET /api/v1/deployments` | Inspect recorded stack validation |

SOAP import accepts a SOAP 1.2 `Envelope` with one `Body` containing the same unqualified flat `inspection` element used in XML imports. Webhooks require a ten-digit Unix timestamp in `X-Inspection-Timestamp` and a hex HMAC-SHA256 signature over the exact bytes of `timestamp + "." + JSON body` in `X-Inspection-Signature`. Timestamps must be within five minutes. Repeated valid messages are deduplicated by inspection identifiers. A rejected import stores its digest, format, timestamp and size for investigation. Raw rejected data stays with the sender.

## Environment and retention

The setup script generates database and broker passwords, the HS256 signing secret, separate ERP and factory credentials, the optional webhook secret and six bootstrap passwords. See `.env.example` for the starting variable names. `INSPECTION_WEBHOOK_SECRET` enables webhook intake. `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` enables OTLP HTTP trace export to an authorized collector. Set the full trace URL, including the collector's trace path. The API, relay, worker and ERP propagate trace context across broker and HTTP boundaries. The application spans omit bodies and authorization headers.

For an authorized model endpoint, set `COPILOT_PROVIDER` to `ollama` or `openai-compatible`, and configure `COPILOT_BASE_URL` and `COPILOT_MODEL`. An OpenAI-compatible endpoint requires HTTPS. Set `COPILOT_API_KEY` when required by that provider.

For local traces, set `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=http://jaeger:4318/v1/traces`, then start the observability profile and open http://127.0.0.1:16686. Jaeger uses in-memory trace storage in this lab. [Jaeger deployment documentation](https://www.jaegertracing.io/docs/1.76/deployment/)

For local model inference, set `COPILOT_PROVIDER=ollama`, `COPILOT_BASE_URL=http://ollama:11434`, and `COPILOT_MODEL` to the model you intend to use. Start with `docker compose --profile ai up -d --wait`, then use `docker compose exec ollama ollama pull MODEL` to download that same model after checking its license and memory requirements. The model service has no host port. [Ollama image tags](https://hub.docker.com/r/ollama/ollama/tags)

The worker checks open incidents for SLA breaches every 30 seconds. It sends one inbox alert per incident occurrence to the active assigned operator, or to all active operators when there is no eligible assignee. The alert links to the incident. A reopened incident starts a new SLA window.

The local lab keeps transactions, events, inbox records and deployment validation evidence in its database volume. There is no automatic purge. For repeatable benchmarks, use a fresh disposable project. Agree on retention, backups, access controls and deletion policy before using a shared installation.

## Portfolio requirement mapping

| Role area | Evidence in the local lab |
| --- | --- |
| Cloud operations | Dependency health, Prometheus/Grafana, optional OTLP tracing, live transaction counters |
| Enterprise integration | Factory simulator, JSON/CSV/XML/SOAP import, signed webhooks, durable ERP delivery and receipt verification |
| Incident response | Grouped delivery failures, triage, evidence timeline, approved replay and RCA download |
| Security operations | Server-side permissions, rotating sessions, role approvals, signed intake and security audit |
| DevOps and QA | Compose, migrations, CI validation records, Trivy, verification suite and load scenarios |

## Troubleshooting

- If `docker info` cannot connect, start Docker Desktop's Linux engine and wait until its server reports ready.
- If Compose reports a required variable is missing, generate `.env` in the repository root and run Compose from that directory.
- If the console fails to load, inspect service status with `docker compose ps` and check `docker compose logs migrate api frontend`.
- If a transaction stays queued, inspect worker and relay logs and the queue counts. Wait for an outstanding publication lease to expire after a worker or database interruption.
- If the Copilot provider is unavailable, continue from the incident's deterministic evidence and approved runbook.
