"""CrossForge Windows Builder — HTTP twin + native GTK desktop."""

from __future__ import annotations

import os
from pathlib import Path

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from studio import ai_bridge
from studio.api import router
from studio.config import SETTINGS
from studio.product import PRODUCT_NAME, PRODUCT_TAGLINE

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "studio" / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    SETTINGS.projects_dir.mkdir(parents=True, exist_ok=True)
    yield
    await ai_bridge.close_client()


app = FastAPI(
    title=PRODUCT_NAME,
    description=PRODUCT_TAGLINE + " — visual designer with any AI assistant",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(router, prefix="/api")
if STATIC.is_dir():
    app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index() -> FileResponse:
    index = STATIC / "index.html"
    if index.is_file():
        return FileResponse(index)
    raise FileNotFoundError("No static UI; use the native GTK app (crossforge-windows)")


def main() -> None:
    import uvicorn

    os.makedirs(SETTINGS.projects_dir, exist_ok=True)
    uvicorn.run(
        "main:app",
        host=SETTINGS.host,
        port=SETTINGS.port,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
