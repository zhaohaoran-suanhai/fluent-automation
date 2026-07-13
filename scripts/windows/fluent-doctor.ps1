[CmdletBinding()]
param(
    [ValidateSet("solver", "meshing")]
    [string]$Mode = "solver",

    [ValidateSet(0, 1, 2)]
    [int]$Level = 1,

    [string]$Output,

    [string]$LaunchReport
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$Python = if (Test-Path -LiteralPath $VenvPython) { $VenvPython } else { "python" }

$Arguments = @(
    "-m",
    "fluent_automation.runtime.doctor",
    "--mode",
    $Mode,
    "--level",
    [string]$Level
)

if ($Output) {
    $Arguments += @("--output", $Output)
}
if ($LaunchReport) {
    $Arguments += @("--launch-report", $LaunchReport)
}

Push-Location $RepoRoot
try {
    & $Python @Arguments
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
