param(
    [Parameter(Mandatory = $true)]
    [string]$PostgresUrl
)

$ErrorActionPreference = "Stop"
$env:CYBERSLEUTH_TEST_POSTGRES_URL = $PostgresUrl

Push-Location (Join-Path $PSScriptRoot "..\backend")
try {
    & .\.venv\Scripts\python.exe -m pytest tests/test_postgresql_live_integration.py -v
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
} finally {
    Pop-Location
}
