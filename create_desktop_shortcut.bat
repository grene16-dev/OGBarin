@echo off
cd /d "%~dp0"
powershell -ExecutionPolicy Bypass -File tools\setup_launcher.ps1
pause
