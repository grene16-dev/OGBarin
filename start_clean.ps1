param(
  [int]$Port = 8010
)

& .\.venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --host 127.0.0.1 --port $Port
