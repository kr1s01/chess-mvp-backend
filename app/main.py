from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth.router import router as auth_router
from app.clubs.router import router as clubs_router
from app.core.config import get_settings
from app.core.database import engine
from app.db.models import Base
from app.games.router import router as games_router
from app.games.websocket import router as games_ws_router
from app.rating.router import router as rating_router
from app.tournaments.router import router as tournaments_router
from app.users.router import router as users_router

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.app_env == "development":
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    yield


app = FastAPI(title=settings.app_name, debug=settings.debug, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[item.strip() for item in settings.cors_origins.split(",") if item.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(users_router, prefix=settings.api_prefix)
app.include_router(games_router, prefix=settings.api_prefix)
app.include_router(rating_router, prefix=settings.api_prefix)
app.include_router(clubs_router, prefix=settings.api_prefix)
app.include_router(tournaments_router, prefix=settings.api_prefix)
app.include_router(games_ws_router, prefix=settings.api_prefix)
