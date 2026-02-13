@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
  echo ERROR: Missing .venv\Scripts\pythonw.exe
  echo Please contact support and send the project logs folder if this persists.
  pause
  exit /b 1
)

".venv\Scripts\pythonw.exe" "tools\one_click_web.py"
exit /b %ERRORLEVEL%
