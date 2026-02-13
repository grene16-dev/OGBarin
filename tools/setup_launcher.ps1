# Creates a Windows desktop shortcut pointing to RUN_OGBARIN.bat
$batPath = Join-Path $PSScriptRoot "..\RUN_OGBARIN.bat"
if (-not (Test-Path $batPath)) {
    throw "Launcher not found: $batPath"
}
$desktop = [Environment]::GetFolderPath("Desktop")
$linkPath = Join-Path $desktop "OGBarin_Tester.lnk"

$WshShell = New-Object -ComObject WScript.Shell
$shortcut = $WshShell.CreateShortcut($linkPath)

$shortcut.TargetPath = $batPath
$shortcut.WorkingDirectory = Split-Path $batPath
$shortcut.Save()

Write-Host "Desktop shortcut created at: $linkPath"
