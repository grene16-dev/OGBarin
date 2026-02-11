# Running backend scripts

## Design Intent (Authoritative)

Before changing behavior, tuning values, copy tone, or progression logic, read:

- BARIN_INTENT.md — Canonical design intent and lure philosophy  
  (backend/docs/BARIN_INTENT.md)

This document defines non-negotiable values.  
If a proposed change conflicts with it, the change is wrong.

Always execute `backend.*` scripts as modules from repo root:

```bash
python -m backend.run_server_smoke
python -m backend.run_arc_harness
```

This ensures proper package resolution on Windows and avoids `ModuleNotFoundError`.

## Browser UI (backend.server)

Run the server:

```bash
python -m uvicorn backend.server:app --reload --port 8010
```

Open:

`http://127.0.0.1:8010`
