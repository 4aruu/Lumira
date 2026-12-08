# Fills in the security settings a fresh backend\.env needs. Safe to run again.
#   - JWT_SECRET: generated only when no JWT_SECRET= line has a value. A blank
#     JWT_SECRET= line is filled in place; otherwise one line is appended.
#   - EXHIBITOR_EMAILS: never written (only you know the addresses); warns when missing or blank.
# The generated secret is never printed.
param(
    [Parameter(Mandatory = $true)][string]$EnvFile,
    [Parameter(Mandatory = $true)][string]$Python
)
$ErrorActionPreference = "Stop"

$Utf8NoBom = New-Object System.Text.UTF8Encoding $false
$Text = [System.IO.File]::ReadAllText($EnvFile)
$NewLine = if ($Text.Contains("`r`n")) { "`r`n" } else { "`n" }

function Test-HasValue([string]$Name) {
    return [regex]::IsMatch($Text, "(?m)^[ \t]*$Name[ \t]*=[ \t]*\S")
}

if (Test-HasValue "JWT_SECRET") {
    Write-Host "JWT_SECRET already set"
} else {
    $Secret = (& $Python -c "import secrets; print(secrets.token_urlsafe(48))").Trim()
    if ($LASTEXITCODE -ne 0 -or $Secret.Length -lt 32) { throw "Could not generate JWT_SECRET" }

    $Blank = [regex]"(?m)^[ \t]*JWT_SECRET[ \t]*=[ \t]*(?=\r?$)"
    if ($Blank.IsMatch($Text)) {
        $Text = $Blank.Replace($Text, "JWT_SECRET=$Secret", 1)
    } else {
        if ($Text.Length -gt 0 -and -not $Text.EndsWith("`n")) { $Text += $NewLine }
        $Text += "JWT_SECRET=$Secret$NewLine"
    }
    [System.IO.File]::WriteAllText($EnvFile, $Text, $Utf8NoBom)
    Write-Host "Generated JWT_SECRET in $EnvFile"
}

if (-not (Test-HasValue "EXHIBITOR_EMAILS")) {
    Write-Host "EXHIBITOR_EMAILS is missing or blank in $EnvFile. Add the dashboard sign-in emails (comma-separated) before running." -ForegroundColor Yellow
}
