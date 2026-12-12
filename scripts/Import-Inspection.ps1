[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string] $Path,

    [ValidateSet('json', 'csv', 'xml', 'soap')]
    [string] $Format
)

$ErrorActionPreference = 'Stop'
$file = Get-Item -LiteralPath $Path
if ($file.PSIsContainer -or $file.Length -eq 0 -or $file.Length -gt 65536) {
    throw 'Choose one nonempty inspection file of at most 64 KiB.'
}

$fileFormat = if ($Format) { $Format } else { $file.Extension.TrimStart('.').ToLowerInvariant() }
$mediaTypes = @{
    json = 'application/json'
    csv = 'text/csv'
    xml = 'application/xml'
    soap = 'application/soap+xml'
}
if (-not $mediaTypes.ContainsKey($fileFormat)) {
    throw 'Use a JSON, CSV, XML or SOAP inspection file.'
}

$envFile = Join-Path (Split-Path -Parent $PSScriptRoot) '.env'
$entry = Select-String -LiteralPath $envFile -Pattern '^FACTORY_KEY=' | Select-Object -First 1
if (-not $entry) {
    throw 'FACTORY_KEY is missing from the local .env file.'
}
$key = $entry.Line.Substring('FACTORY_KEY='.Length).Trim()
if (-not $key) {
    throw 'FACTORY_KEY is empty in the local .env file.'
}

$null = Invoke-RestMethod -UseBasicParsing -Uri 'http://127.0.0.1:8080/health/ready' -TimeoutSec 5
Invoke-RestMethod -UseBasicParsing -Uri 'http://127.0.0.1:8080/api/v1/inspections/import' -Method Post `
    -Headers @{ 'X-Factory-Key' = $key } -ContentType $mediaTypes[$fileFormat] -InFile $file.FullName -TimeoutSec 15
