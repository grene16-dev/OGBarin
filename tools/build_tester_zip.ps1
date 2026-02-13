$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $repoRoot

$distRoot = Join-Path $repoRoot "dist"
$bundleDir = Join-Path $distRoot "tester_bundle"
$zipPath = Join-Path $distRoot "OGBarin_TesterBundle.zip"

Remove-Item -Recurse -Force $bundleDir -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Path $bundleDir -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $bundleDir "tools") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $bundleDir "docs") -Force | Out-Null
New-Item -ItemType Directory -Path $distRoot -Force | Out-Null

Copy-Item -Path (Join-Path $repoRoot "RUN_OGBARIN.bat") -Destination $bundleDir -Force
Copy-Item -Path (Join-Path $repoRoot "tools\run_local.ps1") -Destination (Join-Path $bundleDir "tools") -Force
if (Test-Path (Join-Path $repoRoot "tools\stop_local.ps1")) {
    Copy-Item -Path (Join-Path $repoRoot "tools\stop_local.ps1") -Destination (Join-Path $bundleDir "tools") -Force
}
Copy-Item -Path (Join-Path $repoRoot "docs\RUN_LOCAL.md") -Destination (Join-Path $bundleDir "docs") -Force

$readme = @"
OGBarin Tester Bundle
=====================

1) Unzip this folder.
2) Double-click RUN_OGBARIN.bat
3) Browser should open automatically to local tester UI.
4) Close the launcher window to stop the local server.
"@
Set-Content -Path (Join-Path $bundleDir "README_TESTER.txt") -Value $readme -Encoding ASCII

Remove-Item -Force $zipPath -ErrorAction SilentlyContinue
Compress-Archive -Path (Join-Path $bundleDir "*") -DestinationPath $zipPath -Force
Write-Host "Created $zipPath"
