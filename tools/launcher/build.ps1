$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $repoRoot

$venvPy = Join-Path $repoRoot ".venv\Scripts\python.exe"
if (Test-Path $venvPy) {
    & $venvPy -m pip install pyinstaller
    $pyinstaller = Join-Path $repoRoot ".venv\Scripts\pyinstaller.exe"
} else {
    python -m pip install pyinstaller
    $pyinstaller = "pyinstaller"
}

$distDir = Join-Path $repoRoot "dist"
$buildDir = Join-Path $repoRoot "build\launcher"
New-Item -ItemType Directory -Path $distDir -Force | Out-Null
New-Item -ItemType Directory -Path $buildDir -Force | Out-Null

& $pyinstaller `
  --noconfirm `
  --clean `
  --onefile `
  --name "OGBarin Launcher" `
  --distpath $distDir `
  --workpath $buildDir `
  --paths $repoRoot `
  --hidden-import backend.run_server `
  --hidden-import backend.server `
  --hidden-import backend.main `
  --hidden-import backend.barin.engine `
  --add-data "backend\data;backend\data" `
  --add-data "backend\web;backend\web" `
  tools\launcher\launcher.py

Write-Host "Built: dist\OGBarin Launcher.exe"
