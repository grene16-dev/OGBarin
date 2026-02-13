$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $repoRoot

if (-not (Get-Command pyinstaller -ErrorAction SilentlyContinue)) {
    throw "PyInstaller not found. Install with: python -m pip install pyinstaller"
}

$distDir = Join-Path $repoRoot "dist"
$buildDir = Join-Path $repoRoot "build"
New-Item -ItemType Directory -Path $distDir -Force | Out-Null
New-Item -ItemType Directory -Path $buildDir -Force | Out-Null

pyinstaller `
  --noconfirm `
  --clean `
  --onefile `
  --name OGBarin_Launcher `
  --distpath $distDir `
  --workpath $buildDir `
  --paths $repoRoot `
  --hidden-import backend.run_server `
  --hidden-import backend.main `
  --hidden-import backend.server `
  --add-data "backend\data;backend\data" `
  --add-data "backend\web;backend\web" `
  tools\launcher_app.py

Write-Host ""
Write-Host "Built: dist\\OGBarin_Launcher.exe"
