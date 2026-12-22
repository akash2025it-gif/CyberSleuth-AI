param(
    [string]$BackendPort = "8741",
    [string]$FrontendPort = "4173",
    [string]$LlamaPort = "8742",
    [string]$ModelFilename = "qwen2.5-3b-instruct-q4_k_m.gguf",
    [string]$DatabaseUrl = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$ProtoRoot = Join-Path $RepoRoot "storage\web_prototype"
$CasesRoot = Join-Path $ProtoRoot "cases"
$ReportsRoot = Join-Path $ProtoRoot "generated_reports"
$AuditRoot = Join-Path $ProtoRoot "audit_exports"
$ModelsRoot = Join-Path $RepoRoot "models"
$DbFile = (Join-Path $ProtoRoot "cybersleuth_web_proto.db") -replace "\\", "/"

New-Item -ItemType Directory -Force -Path $ProtoRoot, $CasesRoot, $ReportsRoot, $AuditRoot | Out-Null

if ($DatabaseUrl -like "postgresql*") {
    $env:DEPLOYMENT_MODE = "web"
    $env:APP_ENV = "production"
    if (-not $env:INITIAL_SETUP_TOKEN) {
        $env:INITIAL_SETUP_TOKEN = "local-web-proto-setup-token-123456"
    }
} else {
    $DatabaseUrl = "sqlite+pysqlite:///$DbFile"
    $env:DEPLOYMENT_MODE = "desktop"
    $env:APP_ENV = "development"
    $env:INITIAL_SETUP_TOKEN = ""
}

$env:DATABASE_URL = $DatabaseUrl
$env:SESSION_SECRET_KEY = "local-prototype-session-secret-key-change-in-production-64chars"
$env:COOKIE_SECURE = "false"
$env:COOKIE_SAMESITE = "lax"
$env:PERSISTENT_STORAGE_CONFIGURED = "true"
$env:CORS_ORIGINS = "http://127.0.0.1:$FrontendPort,http://localhost:$FrontendPort"
$env:CASE_WORKSPACES_ROOT = $CasesRoot
$env:REPORTS_OUTPUT_ROOT = $ReportsRoot
$env:AUDIT_EXPORT_ROOT = $AuditRoot
$env:LOCAL_MODELS_DIR = $ModelsRoot
$env:ACTIVE_MODEL_FILENAME = $ModelFilename
$env:ACTIVE_MODEL_LICENSE = "Qwen Research License"
$env:LOCAL_AI_OFFLINE_ONLY = "true"
$env:WEB_CONCURRENCY = "1"

$LlamaExe = Join-Path $RepoRoot "storage\local_llm_runtime\bin\llama-server.exe"
$ModelFilePath = Join-Path $ModelsRoot $ModelFilename
$LlamaUrl = "http://127.0.0.1:$LlamaPort"
$LlamaProc = $null
$StartedLlama = $false

function Test-LlamaHealth {
    param([string]$BaseUrl)
    try {
        $resp = Invoke-WebRequest -Uri "$BaseUrl/health" -UseBasicParsing -TimeoutSec 2
        return ($resp.StatusCode -eq 200)
    } catch {
        return $false
    }
}

if (Test-LlamaHealth -BaseUrl $LlamaUrl) {
    Write-Host "[0/3] Reusing existing loopback llama-server at $LlamaUrl (no duplicate launched)."
    $env:LLAMA_SERVER_URL = $LlamaUrl
} elseif ((Test-Path $LlamaExe) -and (Test-Path $ModelFilePath)) {
    Write-Host "[0/3] Starting loopback-only llama-server ($ModelFilename) at $LlamaUrl..."
    try {
        $LlamaProc = Start-Process -FilePath $LlamaExe `
            -ArgumentList "-m", "`"$ModelFilePath`"", "--host", "127.0.0.1", "--port", $LlamaPort, "-c", "2048", "-t", "4", "-ngl", "0", "-np", "1" `
            -WorkingDirectory $RepoRoot `
            -PassThru -NoNewWindow
        $LlamaReady = $false
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Seconds 1
            if ($LlamaProc.HasExited) { break }
            if (Test-LlamaHealth -BaseUrl $LlamaUrl) {
                $LlamaReady = $true
                break
            }
        }
        if ($LlamaReady) {
            Write-Host "      Loopback llama-server ready (PID=$($LlamaProc.Id))."
            $env:LLAMA_SERVER_URL = $LlamaUrl
            $StartedLlama = $true
        } else {
            Write-Warning "llama-server did not become healthy within 30s; continuing in Deterministic Retrieval Only mode."
            if ($LlamaProc -and -not $LlamaProc.HasExited) {
                Stop-Process -Id $LlamaProc.Id -Force -ErrorAction SilentlyContinue
            }
            $LlamaProc = $null
            $env:LLAMA_SERVER_URL = ""
        }
    } catch {
        Write-Warning "Failed to start llama-server ($($_.Exception.Message)); continuing in Deterministic Retrieval Only mode."
        $LlamaProc = $null
        $env:LLAMA_SERVER_URL = ""
    }
} else {
    Write-Host "[0/3] Local GGUF runtime or weights not found; continuing in Deterministic Retrieval Only mode."
    $env:LLAMA_SERVER_URL = ""
}

$PythonExe = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    throw "Backend virtualenv python not found at $PythonExe"
}

Write-Host "[1/3] Initializing database schema..."
Push-Location (Join-Path $RepoRoot "backend")
try {
    if ($DatabaseUrl -like "postgresql*") {
        & $PythonExe -m alembic upgrade head
    } else {
        & $PythonExe -c "from app.db.session import create_db_engine; from app.db.base import Base; import app.models; Base.metadata.create_all(bind=create_db_engine())"
    }
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

Write-Host "[2/3] Building browser frontend (VITE_BUILD_TARGET=web)..."
$env:VITE_BUILD_TARGET = "web"
Push-Location (Join-Path $RepoRoot "frontend")
try {
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

Write-Host "[3/3] Starting FastAPI backend (http://127.0.0.1:$BackendPort) and Web Frontend (http://127.0.0.1:$FrontendPort/)..."
$BackendProc = Start-Process -FilePath $PythonExe `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", $BackendPort, "--workers", "1" `
    -WorkingDirectory (Join-Path $RepoRoot "backend") `
    -PassThru -NoNewWindow

$FrontendProc = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "preview", "--", "--host", "127.0.0.1", "--port", $FrontendPort `
    -WorkingDirectory (Join-Path $RepoRoot "frontend") `
    -PassThru -NoNewWindow

Write-Host ""
Write-Host "CyberSleuth AI Web Prototype is running:"
Write-Host "  Application URL : http://127.0.0.1:$FrontendPort/"
Write-Host "  Optional About  : http://127.0.0.1:$FrontendPort/about/"
Write-Host "  Backend Health  : http://127.0.0.1:$BackendPort/api/v1/health"
Write-Host "Press Ctrl+C to stop both servers."

try {
    Wait-Process -Id $BackendProc.Id, $FrontendProc.Id
} finally {
    if ($FrontendProc -and -not $FrontendProc.HasExited) {
        Stop-Process -Id $FrontendProc.Id -Force -ErrorAction SilentlyContinue
    }
    if ($BackendProc -and -not $BackendProc.HasExited) {
        Stop-Process -Id $BackendProc.Id -Force -ErrorAction SilentlyContinue
    }
    if ($StartedLlama -and $LlamaProc -and -not $LlamaProc.HasExited) {
        Stop-Process -Id $LlamaProc.Id -Force -ErrorAction SilentlyContinue
    }
}
