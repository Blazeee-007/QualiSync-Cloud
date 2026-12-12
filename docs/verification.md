# Verification

| Check | Command | Scope |
| --- | --- | --- |
| Compose model | `docker compose config --quiet` | YAML, service references, environment interpolation |
| Backend tests | `docker compose exec -T api python -m pytest -q` | Industrial validation and a PostgreSQL test of outbox redelivery after worker rollback |
| Delivery workflow | `node --env-file=.env tests/e2e/recovery.mjs` | Direct RBAC, refresh rotation, quarantine, SOAP, configured webhook signatures, backlog, idempotency, 401 evidence, incident state, approval, replay, inbox isolation, destination reconciliation, PDF, RCA and audit |
| Browser workflows | See below | Role-based navigation, transaction drill-down, sign-out, and SLA alert delivery, privacy and read persistence |
| Image scans | GitHub Actions | Trivy evaluates the backend and frontend images and fails on high and critical findings |

Run the delivery workflow on a fresh local database after the stack is ready. Start with `docker compose up -d --build --wait --scale factory=0` to keep factory traffic from changing the reconciliation totals. The browser analyst test expects the delivery workflow to have produced a verified inspection.

The SLA browser test seeds an overdue incident assigned to the analyst and waits for the scheduled worker to deliver the alert. It removes its incident, notification and audit records after the test. To run this test on its own, append `--grep "SLA alert"` to the Playwright command below.

```powershell
npm.cmd --prefix tests/e2e install
npm.cmd --prefix tests/e2e run installBrowser
node --env-file=.env tests/e2e/node_modules/@playwright/test/cli.js test --config tests/e2e/playwright.config.js
```

## Load measurements

Configure k6 separately and import the generated factory key into the current shell without printing it. Use a fresh lab and stop the factory simulator first.

```powershell
$env:FACTORY_KEY = (Get-Content .env | Where-Object { $_.StartsWith('FACTORY_KEY=') }) -replace '^FACTORY_KEY=', ''
$env:RECORDS = '1000'
$env:VUS = '1'
$env:RPS = '20'
k6 run --summary-trend-stats 'avg,p(50),p(95),p(99),max' tests/load/inspections.js
Remove-Item Env:FACTORY_KEY
```

Record ingestion throughput and latency from k6. Capture resource utilization with `docker stats`, then wait for the processing queue to drain and run reconciliation. Compare source count, destination count, mismatches and duplicates. Increase `RECORDS` to 10000 or 100000 and use a suitable `VUS` value after measuring capacity. The default pace leaves headroom below the factory route limit. To measure intentional rate limiting, raise `RPS` in a separate run and expect the failed-request threshold to flag the HTTP 429 responses. At 20 requests per second, 100,000 requests take at least 83 minutes.

For a controlled queue backlog, pause publishing in the Simulation Lab, run a small batch, capture the outbox count, then resume and measure the time until reconciliation matches. For an isolated worker interruption, stop the worker with `docker compose stop worker` during a fresh run, start it with `docker compose start worker`, then measure recovery and verify duplicate counts. After a destination outage, reset the simulator and verify automatic retries or approved dead-letter replay. The PostgreSQL fault test forces a post-publication rollback and replays the same task token to check idempotent completion.

No live benchmark, coverage figure or recovery-time measurement is available from this workspace.
