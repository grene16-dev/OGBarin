# Alpha NPC

## Status: Proprietary
- Permissions: Evaluation only unless explicitly granted in writing.
- Do not redistribute source, binaries, or project artifacts.

## Running Locally
- Development server (port `8020`):

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.server:app --host 127.0.0.1 --port 8020
```

- Tester/launcher server (port `8010`):

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.server:app --host 127.0.0.1 --port 8010
```
