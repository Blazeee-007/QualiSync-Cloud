$ErrorActionPreference = 'Stop'
$target = Join-Path (Split-Path -Parent $PSScriptRoot) '.env'
if (Test-Path -LiteralPath $target) {
    throw 'A local .env already exists.'
}
$keys = @(
    'POSTGRES_PASSWORD', 'RABBITMQ_PASSWORD', 'JWT_SECRET', 'ERP_TOKEN', 'FACTORY_KEY', 'INSPECTION_WEBHOOK_SECRET',
    'BOOTSTRAP_ANALYST_PASSWORD', 'BOOTSTRAP_MANAGER_PASSWORD', 'BOOTSTRAP_ADMIN_PASSWORD',
    'BOOTSTRAP_AUDITOR_PASSWORD', 'BOOTSTRAP_INTEGRATION_PASSWORD', 'BOOTSTRAP_SECURITY_PASSWORD'
)
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $lines = foreach ($key in $keys) {
        $bytes = New-Object byte[] 32
        $rng.GetBytes($bytes)
        $secret = [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
        "$key=$secret"
    }
    [System.IO.File]::WriteAllLines($target, [string[]]$lines)
} finally {
    $rng.Dispose()
}
Write-Output 'Created .env with per-account credentials and local service secrets.'
