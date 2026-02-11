@echo off
setlocal

cd /d "%~dp0"

set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
    set "PYTHON_EXE=python"
)

start "OGBarin Uvicorn" cmd /k ""%PYTHON_EXE%" -m uvicorn backend.server:app --reload --host 127.0.0.1 --port 8010"

timeout /t 2 /nobreak >nul
start http://127.0.0.1:8010/

endlocal
