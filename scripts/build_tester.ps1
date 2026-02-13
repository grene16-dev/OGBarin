$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $repoRoot

if (-not (Get-Command pyinstaller -ErrorAction SilentlyContinue)) {
    throw "PyInstaller not found. Install first: python -m pip install pyinstaller"
}

$distRoot = Join-Path $repoRoot "dist"
$outDir = Join-Path $distRoot "OGBarinTester"
$buildDir = Join-Path $repoRoot "build\tester"
$exeName = "OGBarinTester"

Remove-Item -Recurse -Force $outDir -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Path $outDir -Force | Out-Null
New-Item -ItemType Directory -Path $buildDir -Force | Out-Null

pyinstaller `
  --noconfirm `
  --clean `
  --onefile `
  --name $exeName `
  --distpath $outDir `
  --workpath $buildDir `
  --paths $repoRoot `
  --hidden-import backend.run_tester_server `
  --hidden-import backend.server `
  --hidden-import backend.main `
  --hidden-import backend.barin.engine `
  --add-data "backend\data;backend\data" `
  --add-data "backend\web;backend\web" `
  backend\run_tester_server.py

$readme = @"
OGBarin Tester Launcher
=======================

1) Unzip this folder.
2) Double-click OGBarinTester.exe
3) Browser opens automatically to the local tester console.

Notes:
- First launch may trigger Windows Defender SmartScreen prompts.
- If a port is busy, launcher auto-selects from 8010..8020.
"@
Set-Content -Path (Join-Path $outDir "README_TESTER.txt") -Value $readme -Encoding ASCII

Write-Host "Built tester distribution at: $outDir"
