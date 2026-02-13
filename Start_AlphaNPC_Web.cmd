@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo ERROR: Missing .venv\Scripts\python.exe
  echo Run setup first, then retry.
  pause
  exit /b 1
)

".venv\Scripts\python.exe" "tools\launcher\launcher.py"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo Launcher failed with exit code %RC%.
  echo Check logs\launcher.log and logs\server.log
  pause
)
exit /b %RC%
