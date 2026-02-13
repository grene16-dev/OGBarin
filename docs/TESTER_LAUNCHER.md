# Tester Launcher (Option B)

## Dev Run (No Packaging)
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run_tester_dev.ps1
```

Behavior:
- Starts local tester server on first free port in `8010..8020`.
- Opens browser automatically to `http://127.0.0.1:<port>/`.
- Writes logs to `.\logs\tester_server.log`.
- Uses existing persistence via JSON state path in user local data.

## Build Distribution (PyInstaller)
```powershell
python -m pip install pyinstaller
powershell -ExecutionPolicy Bypass -File .\scripts\build_tester.ps1
```

Output:
- `dist/OGBarinTester/OGBarinTester.exe`
- `dist/OGBarinTester/README_TESTER.txt`

## Tester Usage
1. Unzip `dist/OGBarinTester/`.
2. Double-click `OGBarinTester.exe`.
3. Browser opens automatically to local tester console.

## Known Issues
- If Windows Defender SmartScreen appears, click `More info` and run anyway (internal testing only).
- If all ports `8010..8020` are in use, close other local services and relaunch.
- If browser does not open automatically, manually open the printed local URL.
