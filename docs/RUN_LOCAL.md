# Run Local (Windows)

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
