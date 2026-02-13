from __future__ import annotations

import runpy
from pathlib import Path


def _canonical_launcher() -> Path:
    return Path(__file__).resolve().parent / "launcher" / "launcher.py"


def main() -> int:
    target = _canonical_launcher()
    if not target.exists():
        raise FileNotFoundError(f"Missing canonical launcher: {target}")
    try:
        runpy.run_path(str(target), run_name="__main__")
        return 0
    except SystemExit as exc:
        code = exc.code
        return int(code) if isinstance(code, int) else 0


if __name__ == "__main__":
    raise SystemExit(main())
