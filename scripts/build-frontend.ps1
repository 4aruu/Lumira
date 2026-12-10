# Rebuild the screens only when their source changed. Packages are reinstalled (which needs
# the internet) only when the lockfile changed. If a rebuild fails, the last good build stays.
param([Parameter(Mandatory = $true)][string]$Frontend)
$ErrorActionPreference = "Stop"

$DistIndex = Join-Path $Frontend "dist\index.html"
$HasBuild = Test-Path $DistIndex
$NewestSrc = Get-ChildItem (Join-Path $Frontend "src") -Recurse -File |
    Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
if ($HasBuild -and $NewestSrc.LastWriteTimeUtc -le (Get-Item $DistIndex).LastWriteTimeUtc) {
    Write-Host "Screens are up to date"
    exit 0
}

Write-Host "Building the screens"
$Installed = Join-Path $Frontend "node_modules\.package-lock.json"
$Lockfile = Join-Path $Frontend "package-lock.json"
$NeedsInstall = (-not (Test-Path $Installed)) -or
    ((Get-Item $Lockfile).LastWriteTimeUtc -gt (Get-Item $Installed -Force).LastWriteTimeUtc)

Push-Location $Frontend
try {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw "Node.js is not installed" }
    if ($NeedsInstall) {
        npm ci
        if ($LASTEXITCODE -ne 0) { throw "npm ci failed" }
    }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "npm run build failed" }
} catch {
    if ($HasBuild -and (Test-Path $DistIndex)) {
        Write-Host "WARNING: $_. Using the previous version of the screens." -ForegroundColor Yellow
        exit 0
    }
    Write-Host "Lumira's screens could not be built: $_. Check the internet connection and that Node.js is installed." -ForegroundColor Red
    exit 1
} finally {
    Pop-Location
}
