# Run Local (Windows)

## One-Click Launcher
1. Double-click `OGBarin_Tester.lnk` on your Desktop.
2. If not present, open PowerShell and run:
```powershell
cd <path to OGBarin>
powershell -ExecutionPolicy Bypass -File .\tools\setup_launcher.ps1
```
This creates the shortcut.
3. Double-click the desktop shortcut to start Barin and open the browser.
4. Shortcut targets `RUN_OGBARIN.bat` (canonical launcher path).

## Run One-Click Launcher (dev)
```powershell
python tools/launcher/launcher.py
```

## Legacy Simple Launcher
```powershell
.\launch_ogbarin.bat
```
- Compatibility alias that forwards to `RUN_OGBARIN.bat`.

## Create Desktop Shortcut (Automatic)
```powershell
.\create_desktop_shortcut.bat
```
- Creates `OGBarin_Tester.lnk` on your Windows desktop pointing to `RUN_OGBARIN.bat`.

## 1) Activate Virtual Environment
```powershell
.\.venv\Scripts\Activate.ps1
```

## 2) Run CLI Loop
```powershell
python -m backend.run_day2_loop
```

## 3) Run API Server + Tester UI
```powershell
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8010
```
- Open `http://127.0.0.1:8010/`

## 4) Green Test Commands
```powershell
python -m backend.tools.lint_phrase_corpus
python -m compileall backend tests
python -m unittest backend.tests_smoke_turns -v
python -m unittest tests.test_roles tests.test_phrase_bank tests.test_rumor_distortion tests.test_persistence tests.test_perf_regression -v
```

## Build Tester Bundle Zip
```powershell
powershell -ExecutionPolicy Bypass -File tools\build_tester_zip.ps1
```
- Output: `dist\OGBarin_TesterBundle.zip`

## Build One-Click EXE (PyInstaller)
```powershell
python -m pip install pyinstaller
powershell -ExecutionPolicy Bypass -File tools\build_launcher_exe.ps1
```
- Output: `dist\OGBarin_Launcher.exe`
- Double-click `OGBarin_Launcher.exe` to start server + open browser.

## Common Errors and Fixes
- Port in use (`[Errno 10048]`):
  - Change port: `--port 8011`
  - Or stop existing process using the port.
- PowerShell script execution blocked:
  - Run once: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`
- Unicode/encoding odd characters in terminal:
  - Use UTF-8 before running app: `chcp 65001`
- Missing dependencies:
  - Reinstall into active venv: `python -m pip install -r requirements.txt` (if present).
