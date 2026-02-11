"""
Canonical FastAPI entrypoint for OGBarin.

Use:
  uvicorn backend.main:app --reload --port 8010
"""

from backend.server import app

