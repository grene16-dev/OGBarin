<#
Usage:
  .\start_dev.ps1
  .\start_dev.ps1 -Port 8011
  .\start_dev.ps1 -App server -Port 8010

Description:
  Activates the local .venv environment and starts FastAPI with uvicorn.
  Choose app target with -App:
    - main   -> backend.main:app   (chat/db API)
    - server -> backend.server:app (Barin /turn API)
#>

[CmdletBinding()]
param(
    [ValidateSet("main", "server")]
    [string]$App = "main",
    [int]$Port = 8010
)

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $projectRoot

$activateScript = Join-Path $projectRoot ".venv\Scripts\Activate.ps1"
if (-not (Test-Path $activateScript)) {
    Write-Host "Virtual environment activation script not found: $activateScript" -ForegroundColor Red
    Write-Host "Create it first with: py -m venv .venv" -ForegroundColor Yellow
    exit 1
}

Write-Host "Project root: $projectRoot" -ForegroundColor Cyan
Write-Host "Activating virtual environment..." -ForegroundColor Cyan
. $activateScript

switch ($App) {
    "main" { $target = "backend.main:app" }
    "server" { $target = "backend.server:app" }
    default {
        Write-Host "Unsupported app target: $App" -ForegroundColor Red
        exit 1
    }
}

Write-Host "Starting development server on http://127.0.0.1:$Port" -ForegroundColor Green
Write-Host "App target: $target" -ForegroundColor Cyan
Write-Host "Command: uvicorn $target --reload --host 127.0.0.1 --port $Port" -ForegroundColor DarkGray

& uvicorn $target --reload --host 127.0.0.1 --port $Port
