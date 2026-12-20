param(
    [Parameter(Mandatory = $true)][string]$EndpointUrl,
    [Parameter(Mandatory = $true)][string]$BucketName,
    [Parameter(Mandatory = $true)][string]$AccessKeyId,
    [Parameter(Mandatory = $true)][string]$SecretAccessKey,
    [string]$Region = "auto"
)

$ErrorActionPreference = "Stop"
$env:CYBERSLEUTH_TEST_R2_ENDPOINT = $EndpointUrl
$env:CYBERSLEUTH_TEST_R2_BUCKET = $BucketName
$env:CYBERSLEUTH_TEST_R2_ACCESS_KEY_ID = $AccessKeyId
$env:CYBERSLEUTH_TEST_R2_SECRET_ACCESS_KEY = $SecretAccessKey
$env:CYBERSLEUTH_TEST_R2_REGION = $Region

Push-Location (Join-Path $PSScriptRoot "..\backend")
try {
    & .\.venv\Scripts\python.exe -m pytest tests/test_r2_live_integration.py -v
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}
