$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $repoRoot

$distExe = Join-Path $repoRoot "dist\OGBarin Launcher.exe"
if (-not (Test-Path $distExe)) {
    throw "Missing dist\OGBarin Launcher.exe. Run tools\launcher\build.ps1 first."
}

$releaseDir = Join-Path $repoRoot "release"
New-Item -ItemType Directory -Path $releaseDir -Force | Out-Null

$bundleName = "OGBarin_TestBundle_{0}" -f (Get-Date -Format "yyyyMMdd")
$bundleDir = Join-Path $releaseDir $bundleName
$zipPath = Join-Path $releaseDir ($bundleName + ".zip")

Remove-Item -Recurse -Force $bundleDir -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Path $bundleDir -Force | Out-Null

Copy-Item -Path $distExe -Destination (Join-Path $bundleDir "OGBarin Launcher.exe") -Force
Copy-Item -Path (Join-Path $repoRoot "release\README_TESTER.txt") -Destination (Join-Path $bundleDir "README_TESTER.txt") -Force

Remove-Item -Force $zipPath -ErrorAction SilentlyContinue
Compress-Archive -Path (Join-Path $bundleDir "*") -DestinationPath $zipPath -Force

Write-Host "Created: $zipPath"
