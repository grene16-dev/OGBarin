@echo off
setlocal
cd /d "C:\Users\John\Documents\OGBarin"

REM Ensure logs folder exists
if not exist "logs" mkdir "logs"

REM Start server in background (keeps running) and log output
start "OGBarin Server" /min cmd /c "".\.venv\Scripts\python.exe" -m uvicorn backend.server:app --host 127.0.0.1 --port 8010 >> "logs\server.log" 2>&1"

REM Wait until the server is actually listening on 8010 (max ~15 seconds)
set "OK="
for /l %%i in (1,1,15) do (
  powershell -NoProfile -Command "try { $c = New-Object Net.Sockets.TcpClient('127.0.0.1',8010); $c.Close(); exit 0 } catch { exit 1 }" >nul 2>&1
  if not errorlevel 1 (
    set "OK=1"
    goto :OPEN
  )
  timeout /t 1 >nul
)

:OPEN
REM Open in a NEW Edge window if available; otherwise default browser
if exist "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" (
  start "" "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --new-window "http://127.0.0.1:8010"
) else (
  start "" "http://127.0.0.1:8010"
)

REM If server didn't come up, open the log for diagnosis
if not defined OK (
  start "" notepad "logs\server.log"
)

endlocal
exit
