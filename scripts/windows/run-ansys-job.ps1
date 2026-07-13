[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Job
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python)) {
    throw "Repository virtual environment was not found: $Python"
}

Push-Location $RepoRoot
try {
    & $Python -m fluent_automation.cli.ansys_job --job $Job
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
