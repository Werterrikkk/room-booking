import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import httpx
import yaml
from fastapi import APIRouter, FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.calendar import Calendar
from app.config import Settings
from app.handlers import install_handlers
from app.routers import auth, bookings, equipment, resources
from app.worker import cleanup


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings()
    engine = create_async_engine(
        settings.connection_url(), pool_pre_ping=True, hide_parameters=True
    )
    app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with httpx.AsyncClient(
            base_url=str(settings.calendar_base_url), timeout=httpx.Timeout(1.5, connect=1.0)
        ) as client:
            app.state.calendar = Calendar(client)
            task = asyncio.create_task(cleanup(app.state.sessions, settings.cleanup_interval))
            try:
                yield
            finally:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
    finally:
        await engine.dispose()


app = FastAPI(title="Meeting Room Booking API", lifespan=lifespan)
install_handlers(app)
api = APIRouter(prefix="/api/v1")


@api.get("/health", operation_id="healthCheck")
async def health() -> dict[str, str]:
    return {"status": "ok"}


api.include_router(auth.router)
api.include_router(resources.router)
api.include_router(bookings.router)
api.include_router(equipment.router)
app.include_router(api)
contract = yaml.safe_load((Path(__file__).resolve().parents[1] / "openapi.yaml").read_text())


def openapi() -> dict:
    return contract


app.openapi = openapi
