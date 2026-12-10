# Lumira one-time / repeatable setup. Safe to run again: every step is idempotent.
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Python = Join-Path $Root ".venv\Scripts\python.exe"

function Invoke-Checked {
    param([string]$Exe, [string[]]$Arguments)
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $Exe $($Arguments -join ' ')" }
}

# 1. Virtual environment (Python 3.13 via the py launcher)
if (-not (Test-Path $Python)) {
    Write-Host "Creating virtual environment in .venv"
    Invoke-Checked "py" @("-3.13", "-m", "venv", (Join-Path $Root ".venv"))
} else {
    Write-Host "Virtual environment found"
}

# 2. Dependencies (no-op when already satisfied)
Invoke-Checked $Python @("-m", "pip", "install", "--disable-pip-version-check", "-q",
    "-r", (Join-Path $Backend "requirements-dev.txt"))
Write-Host "Dependencies installed"

# 3. Environment file (never overwrites an existing .env)
$EnvFile = Join-Path $Backend ".env"
if (-not (Test-Path $EnvFile)) {
    Copy-Item (Join-Path $Backend ".env.example") $EnvFile
    Write-Host "Created backend\.env from .env.example. Fill in SMTP_EMAIL and SMTP_PASSWORD before running." -ForegroundColor Yellow
} else {
    Write-Host "backend\.env found"
}
# JWT_SECRET is generated once (never overwritten); EXHIBITOR_EMAILS is checked
& (Join-Path $PSScriptRoot "ensure-env.ps1") -EnvFile $EnvFile -Python $Python

# 4. Speech models (about 0.5 GB, downloaded once; no-op when already there)
Push-Location $Backend
try {
    Invoke-Checked $Python @("get_models.py")
} finally {
    Pop-Location
}

# 5. Database migrations
Push-Location $Backend
try {
    Invoke-Checked $Python @("-m", "alembic", "upgrade", "head")
} finally {
    Pop-Location
}
Write-Host "Setup complete" -ForegroundColor Green
