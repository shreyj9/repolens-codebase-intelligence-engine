from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router
from app.core.cache import cache
from app.core.config import get_settings
from app.db import database_is_ready, init_db
from app.indexer.extractor import CodeExtractor


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Codebase intelligence, search, and dependency-impact analysis API.",
    lifespan=lifespan,
)
app.include_router(router)


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok" if database_is_ready() else "degraded",
        "database": database_is_ready(),
        "redis": cache.ping(),
        "parser": CodeExtractor().backend_name,
    }
