from contextlib import asynccontextmanager

import structlog

import app.utils.logger  # noqa: F401 — configure structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import calls, health, websocket
from app.config import settings
from app.db.database import engine
from app.db.models import Base

log = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Starting SIP AI Voice Agent Backend")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()
    log.info("Shutdown complete")


app = FastAPI(
    title="SIP AI Voice Agent",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api/v1")
app.include_router(calls.router, prefix="/api/v1/calls", tags=["Calls"])
app.include_router(websocket.router, prefix="/ws", tags=["WebSocket"])
