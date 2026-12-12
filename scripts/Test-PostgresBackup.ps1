param(
    [Parameter(Mandatory)]
    [string]$BackupPath
)

$ErrorActionPreference = 'Stop'

function Invoke-Compose {
    & docker compose @args
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose $($args[0]) failed with exit code $LASTEXITCODE."
    }
}

$destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($BackupPath)
if (Test-Path -LiteralPath $destination) {
    throw "Backup path already exists: $destination"
}
if (-not (Test-Path -LiteralPath (Split-Path -Parent $destination) -PathType Container)) {
    throw 'The backup directory must already exist.'
}

$suffix = [guid]::NewGuid().ToString('N')
$archive = "/tmp/qualisync-$suffix.dump"
$restoreDatabase = "qualisync_restore_$suffix"
$partial = "$destination.$suffix.partial"
$restoreCreated = $false

try {
    Invoke-Compose exec -T postgres pg_dump -U qualisync -d qualisync -Fc -f $archive
    Invoke-Compose cp "postgres:${archive}" $partial
    Move-Item -LiteralPath $partial -Destination $destination
    Invoke-Compose cp $destination "postgres:${archive}"

    Invoke-Compose exec -T postgres createdb -U qualisync -T template0 $restoreDatabase
    $restoreCreated = $true
    Invoke-Compose exec -T postgres pg_restore -U qualisync -d $restoreDatabase --exit-on-error --single-transaction $archive
    Invoke-Compose exec -T postgres psql -X -v ON_ERROR_STOP=1 -U qualisync -d $restoreDatabase -c @'
SELECT
    (SELECT version_num FROM alembic_version) AS schema_revision,
    (SELECT count(*) FROM transactions) AS transactions,
    (SELECT count(*) FROM outbox) AS outbox_records,
    (SELECT count(*) FROM incidents) AS incidents,
    (SELECT count(*) FROM audit_events) AS audit_events;
'@
    Write-Output "Backup restored and checked: $destination"
}
finally {
    try {
        if ($restoreCreated) {
            Invoke-Compose exec -T postgres dropdb -U qualisync $restoreDatabase
        }
    }
    finally {
        try {
            Invoke-Compose exec -T postgres rm -f $archive
        }
        finally {
            if (Test-Path -LiteralPath $partial) {
                Remove-Item -LiteralPath $partial
            }
        }
    }
}
