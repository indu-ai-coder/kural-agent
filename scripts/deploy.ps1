# PowerShell wrapper: runs scripts/deploy.sh through Git Bash (the script itself is bash).
#   .\scripts\deploy.ps1 all      # or: iam | mock | relay | web | ttl | urls
# Without Git for Windows, run scripts/deploy.sh from Cloud Shell instead (see docs/deploy.md).
param([Parameter(Mandatory = $true)][string]$Target)

$bash = Join-Path $env:ProgramFiles "Git\bin\bash.exe"
if (-not (Test-Path $bash)) {
    throw "Git Bash not found at $bash. Install Git for Windows, or run scripts/deploy.sh in Cloud Shell."
}
Push-Location (Join-Path $PSScriptRoot "..")
try {
    & $bash "scripts/deploy.sh" $Target
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
