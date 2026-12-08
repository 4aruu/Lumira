# Start Lumira: rebuild the frontend if it is stale, then serve everything on port 8000.
#   powershell -ExecutionPolicy Bypass -File scripts\run.ps1
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$Python = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) { throw "No .venv found. Run scripts\setup.ps1 first." }

# Rebuild the frontend when dist is missing or older than the newest source file.
$DistIndex = Join-Path $Frontend "dist\index.html"
$NewestSrc = Get-ChildItem (Join-Path $Frontend "src") -Recurse -File |
    Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
$Stale = (-not (Test-Path $DistIndex)) -or
    ($NewestSrc -and $NewestSrc.LastWriteTimeUtc -gt (Get-Item $DistIndex).LastWriteTimeUtc)

if ($Stale) {
    Write-Host "Building frontend"
    Push-Location $Frontend
    try {
        npm ci
        if ($LASTEXITCODE -ne 0) { throw "npm ci failed" }
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "npm run build failed" }
    } finally {
        Pop-Location
    }
} else {
    Write-Host "Frontend build is up to date"
}

# Legacy modules print emoji; force UTF-8 so redirected output cannot crash startup.
$env:PYTHONUTF8 = "1"

Push-Location $Backend
try {
    & $Python -m uvicorn main:app --host 0.0.0.0 --port 8000
} finally {
    Pop-Location
}
