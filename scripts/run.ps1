# Start Lumira on port 8000 and open it in the browser. "Start Lumira.cmd" runs this.
#   powershell -ExecutionPolicy Bypass -File scripts\run.ps1
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$EnvFile = Join-Path $Backend ".env"

if (-not (Test-Path $Python) -or -not (Test-Path $EnvFile)) {
    Write-Host "Lumira is not set up on this computer yet. Connect to the internet and run:" -ForegroundColor Yellow
    Write-Host "  powershell -ExecutionPolicy Bypass -File `"$(Join-Path $PSScriptRoot 'setup.ps1')`""
    exit 1
}

# Generates JWT_SECRET if it is missing; start.py asks for or explains anything else.
& (Join-Path $PSScriptRoot "ensure-env.ps1") -EnvFile $EnvFile -Python $Python

& (Join-Path $PSScriptRoot "build-frontend.ps1") -Frontend (Join-Path $Root "frontend")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# Legacy modules print emoji; force UTF-8 so redirected output cannot crash startup.
$env:PYTHONUTF8 = "1"

Push-Location $Backend
try {
    & $Python start.py
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
