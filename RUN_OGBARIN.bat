@echo off
setlocal
cd /d "%~dp0"

echo [OGBarin] Launching local tester server...
echo [OGBarin] Close this window to stop.

powershell -ExecutionPolicy Bypass -File tools\run_local.ps1
