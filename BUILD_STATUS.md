# Build status

| Phase | Source delivered | Remaining evidence or work |
| --- | --- | --- |
| 1. Foundation | Compose topology, eight revisions, bootstrap, session rotation and backend RBAC | Compose validation, migration to revision 0008 and browser sign-in passed. |
| 2. Industrial data | Three factories, tolerance evaluation, simulated ERP, JSON/XML/CSV/SOAP import, signed webhooks and quarantine metadata | General connector registration, arbitrary mappings, configurable equipment uptime, and authorized SAP/PiWeb adapters remain pending. |
| 3. Reliable processing | Confirmed RabbitMQ publication, outbox leases, database-backed retry and dead-letter state, circuit breaker, idempotent ERP and scheduled reconciliation | PostgreSQL rollback and recovery smoke tests passed. Broker-native retry, dead-letter and quarantine queues and Azure Service Bus remain pending. |
| 4. Observability | Health and readiness, metrics, Grafana, live updates and optional OTLP tracing | Live scrape/export validation, expanded service metrics, configurable alert thresholds and maintenance suppression remain pending. |
| 5. Incidents and recovery | Grouped delivery incidents, operator assignment, severity and SLA targets, audit-driven timeline, approval and verification, RCA, recovery inbox and automated SLA breach alerts | Browser verification of SLA delivery passed. Editable SLA policies, attachments, broader recovery workflows and external notifications remain pending. |
| 6. Security | Argon2id, rotating sessions, direct RBAC, reviewer-approved role changes, local event view and Trivy workflow | Live RBAC/scan evidence, OIDC/Entra sign-in, key lifecycle management, tenant isolation and optional Sentinel/Defender connections remain pending. |
| 7. Copilot and runbooks | Approved repository runbooks, deterministic evidence-based diagnostics, optional Ollama and OpenAI-compatible drafts | Provider verification and a runbook editing and approval workflow remain pending. |
| 8. Console and change tracking | Live operations UI, filters, workflow forms, inbox, report catalog, theme setting, Tailwind utilities and CI deployment evidence intake | Frontend build and Playwright verification passed. shadcn/ui and an environment selector remain pending. |
| 9. Azure | Private Linux VM Terraform template, optional Log Analytics queries and KQL guide | Nothing provisioned or validated in Azure. Other managed adapters remain pending. |
| 10. Verification | Backend unit and PostgreSQL fault tests, recovery smoke journey, Playwright tests, k6 harness and demo guide | All 16 backend tests, the recovery smoke test and all four Playwright tests passed. Image scan results and benchmarks are pending. |

## Verified in this workspace

- A logical PostgreSQL backup and restore drill passed on a disposable database. The host archive restored successfully with Alembic revision `0008` and the seeded synthetic audit record. Off-host backups and full service recovery remain pending.

- On 2026-12-12 the recovery smoke test and all four Playwright tests passed on an isolated Compose project with a fresh database. The SLA browser test exercised scheduled delivery, the incident link, read state across sign-ins and isolation from an unrelated operator.

- On 2026-12-12 Docker Desktop's Linux engine started, Compose built the images and the local services became healthy with the factory simulator disabled. PostgreSQL reported Alembic revision `0008` at head. All 16 backend tests passed, the frontend production build passed, the console returned HTTP 200 and Celery logged successful scheduled SLA checks.

- Generated per-account and service credentials in the ignored `.env` file using `scripts/New-LocalEnv.ps1`.
- Validated the Compose model with both optional profiles enabled using `docker compose --profile observability --profile ai config --quiet`.
- Checked the JavaScript syntax of the smoke tests, browser tests, CI evidence script and k6 scenario. The PowerShell parser accepted the environment setup script.
- Validated the hosted Compose override. The resolved default service set excludes the factory generator, all applicable services disable failure injection, and the frontend remains bound to loopback. Runtime verification is pending.

## Earlier verification attempts

- Test rerun on 2026-12-10 launched Docker Desktop through Windows automation. The Linux engine pipe became available, but the execution session received `Access is denied` when Compose tried to use it. The recovery smoke test reached its first HTTP request and got `ECONNREFUSED` at `127.0.0.1:8080`. Compose model validation and JavaScript and PowerShell syntax checks passed again.

- `docker compose up -d --build --wait` stopped before building because the Windows Docker Engine named pipe was unavailable. Starting Docker Desktop from the workspace did not make either the default or Desktop Linux engine reachable.
- The Windows Python launcher found no interpreter. npm dependency retrieval failed with `EACCES` against the registry. The frontend build, unit suite, database migrations, API smoke test, Playwright run, image scan and runtime metrics have no execution evidence from this workspace.
