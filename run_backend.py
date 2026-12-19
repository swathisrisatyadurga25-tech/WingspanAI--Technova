"""Start the Wingspan AI FastAPI backend and web dashboard."""

from __future__ import annotations

import uvicorn

from config.settings import load_settings


def main() -> None:
    settings = load_settings()
    uvicorn.run(
        "backend.main:app",
        host=settings.host,
        port=settings.port,
        reload=(settings.environment == "development"),
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
