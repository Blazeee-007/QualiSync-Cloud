# QualiSync Cloud

**Industrial integration reliability and security operations**

**Connect. Monitor. Investigate. Recover. Secure.**

QualiSync Cloud follows a quality inspection from the factory gateway to a verified ERP receipt. When delivery fails, an analyst can open a correlated incident, identify affected records, and request replay. A separate approver authorizes the recovery, and reconciliation checks the stored destination records before the incident can be resolved.

This independent portfolio project ships with synthetic factories and an ERP simulator. You can also import an approved, de-identified inspection from a real measurement source into the local lab. The project has no affiliation with ZEISS.

## What to try

| Workflow | What to look for |
| --- | --- |
| Import and trace an inspection | API-key validation, a correlation ID, an outbox publication, and a verified receipt |
| Simulate an ERP credential failure | A real HTTP 401, transaction evidence, and a grouped incident |
| Recover affected records | Independent approval, idempotent replay, reconciliation, and an audit trail |
| Review operational evidence | Live dashboard, service health, incident reports, and an optional evidence-based Copilot draft |

**Release status:** Development lab. Compose validation, frontend build, database migration, backend tests and end-to-end verification passed locally. Image scan results are pending. See [build status](BUILD_STATUS.md).

## Run the local lab

Install Docker Desktop with the Linux engine and Docker Compose v2. Node.js 22 or later is required for the host-side smoke and browser tests. The containers provide Python 3.12 and the frontend build runtime. The Compose stack requires no cloud subscription or LLM account.

From the repository root in PowerShell:

```powershell
docker info
.\scripts\New-LocalEnv.ps1
docker compose config --quiet
docker compose up -d --build --wait
```

The setup script creates `.env` with independent random passwords and service credentials. It preserves an existing file. Sign in with username `analyst` and the value of `BOOTSTRAP_ANALYST_PASSWORD` in your local `.env`. Keep the file private and use separate browser profiles for each role during the demo. Bootstrap creates missing accounts. Existing database accounts retain their passwords across restarts.

Run the credential setup once per checkout. If `.env` already exists, continue at `docker compose config --quiet`.

| Address | Purpose |
| --- | --- |
| http://127.0.0.1:8080 | Operations console |
| http://127.0.0.1:8080/docs | Swagger UI |
| http://127.0.0.1:8080/health/ready | API readiness |
| http://127.0.0.1:9090 | Prometheus with the observability profile |
| http://127.0.0.1:3000 | Grafana with the observability profile |

Start Prometheus and Grafana with `docker compose --profile observability up -d --wait`. Stop the stack with `docker compose --profile observability down`. The named PostgreSQL and RabbitMQ volumes persist across restarts. Back up any required evidence before deliberately removing local volumes.

## Follow an inspection

```mermaid
flowchart LR
    F[Three synthetic factories] --> G[FastAPI gateway]
    G --> P[(PostgreSQL transaction and outbox)]
    P --> R[Outbox relay]
    R --> Q[RabbitMQ]
    Q --> W[Celery worker]
    W --> E[Simulated ERP]
    E --> D[(ERP records)]
    W -->|Compare receipt and commit outcome| P
    C[React console] <-->|REST and SSE| G
    M[Prometheus and Grafana] --> G
```

The gateway validates and commits the record and outbox row together. The relay uses broker confirmations and a publication lease. The worker locks the source transaction, checks its delivery token, delivers with an idempotent ERP request, and reads the receipt back. Its database commit records the outcome and retires or reschedules the outbox row. An expired lease makes uncommitted work eligible for republishing. RabbitMQ can deliver a task more than once, and the correlation ID and database constraints protect the business record.

## Stack and hosting

React, TypeScript, and Vite serve the console. FastAPI and SQLAlchemy handle intake and reporting. Alembic manages PostgreSQL schema revisions. Celery, RabbitMQ, and Redis support asynchronous processing. Prometheus, Grafana, and OpenTelemetry provide optional observability.

Use the [private hosting guide](docs/hosting.md) for an isolated VM demo. It includes a Compose override that disables factory generation, failure injection, and lab replay. Review the release gates before exposing the application publicly or ingesting enterprise data.

## Project guides

- [Five-minute recruiter demonstration](docs/demo.md)
- [Import a real inspection into the local lab](docs/inspection-data.md)
- [Architecture, API, roles, and requirement mapping](docs/platform.md)
- [Verification and load test commands](docs/verification.md)
- [Optional Azure deployment and KQL queries](docs/azure.md)
- [Security model](SECURITY.md)
- [Phase status and evidence](BUILD_STATUS.md)
- [Architectural decisions](PROJECT_DECISIONS.md)
- [MIT license](LICENSE)
