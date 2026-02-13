from __future__ import annotations

import logging
import os
import time

import uvicorn


def main() -> int:
    host = os.getenv("OGBARIN_HOST", "127.0.0.1")
    port = int(os.getenv("OGBARIN_PORT", "8010"))
    log_path = os.getenv("OGBARIN_LOG_PATH", "").strip()
    if log_path:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        handlers: list[logging.Handler] = [logging.StreamHandler()]
        try:
            handlers.insert(0, logging.FileHandler(log_path, encoding="utf-8"))
        except OSError:
            fallback = os.path.join(os.path.dirname(log_path), f"server-{time.strftime('%Y%m%d-%H%M%S')}.log")
            handlers.insert(0, logging.FileHandler(fallback, encoding="utf-8"))
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
            handlers=handlers,
        )
        logging.getLogger(__name__).info("starting_server host=%s port=%s", host, port)
    uvicorn.run("backend.server:app", host=host, port=port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
