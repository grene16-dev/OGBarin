from __future__ import annotations

import os
import sys
from pathlib import Path


def runtime_root() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            return Path(meipass)
    return Path(__file__).resolve().parents[1]


def runtime_path(*parts: str) -> Path:
    root = runtime_root()
    return root.joinpath(*parts)


def user_data_path() -> Path:
    if os.name == "nt":
        base = os.getenv("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    else:
        base = os.getenv("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    p = Path(base) / "OGBarin"
    p.mkdir(parents=True, exist_ok=True)
    return p
