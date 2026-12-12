# Private hosting

Use an isolated VM and connect through SSH or an approved private network. The frontend binds to VM loopback. PostgreSQL, Redis, RabbitMQ and the ERP have no public host ports in the core Compose model.

## Start a separate hosted deployment

Copy a clean checkout to the VM, install Docker and Compose, and run the credential setup once in the repository root. Use credentials unique to this installation. The hosted application should use its own PostgreSQL volume and broker state.

```powershell
./scripts/New-LocalEnv.ps1
docker compose -p qualisync-hosted -f docker-compose.yml -f compose.hosted.yaml config --quiet
docker compose -p qualisync-hosted -f docker-compose.yml -f compose.hosted.yaml up -d --build --wait
```

The override disables the factory generator by default, rejects failure-injection requests and lab recovery approvals, and makes the bundled ERP ignore any stored failure modes. It retains the simulated ERP and a loopback HTTP frontend. On your workstation, start an SSH tunnel to the VM and open http://127.0.0.1:8080, using an available local port.

```sh
ssh -N -L 8080:127.0.0.1:8080 user@private-vm
```

Use `-p qualisync-hosted` and both Compose files for subsequent `ps`, `logs`, and `down` commands. Keep lab and hosted stacks on separate hosts or run them at different times to avoid a loopback port collision.

## PostgreSQL backup and restore drill

Run the drill from the checkout on an isolated copy of the pilot database. Choose an access-restricted backup directory outside the checkout for real data. Set `COMPOSE_PROJECT_NAME` and `COMPOSE_FILE` to match the intended stack when the defaults differ. On Windows, separate entries in `COMPOSE_FILE` with a semicolon.

```powershell
./scripts/Test-PostgresBackup.ps1 -BackupPath C:/restricted-backups/qualisync-pilot.dump
```

The script creates a custom-format PostgreSQL archive at a new path and restores a copy of that archive into a temporary database. It reports the restored migration revision and row counts for transactions, outbox entries, incidents, and audit events. It removes the temporary database and keeps the host archive. The exercise covers a logical PostgreSQL backup. Configure off-host storage, retention, scheduled backups, and full service recovery separately for the pilot.

## Release gates

| Gate | Required evidence |
| --- | --- |
| Build and behavior | Migration on a clean database and an upgrade copy, backend and browser suites, recovery smoke journey, image scans |
| Public transport and access | TLS termination, an access boundary at the edge, verified proxy handling, independently managed account and session policy |
| Data and secrets | Approved records, service-specific credentials, rotation, audit retention, backup and restore exercise |
| Operations | Readiness and dependency alarms, a rollback procedure, measured load and failure recovery |
| Real ERP | Authorized test destination, scoped integration identity, verified receipts, duplicate prevention |

A private demo is the supported first deployment. Azure work is optional and requires a separately approved subscription and resources. [Azure guide](azure.md)
