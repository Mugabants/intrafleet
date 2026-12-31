import asyncio
import contextlib
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.alerts import router as alerts_router
from app.api.engine import router as engine_router
from app.api.zones import router as zones_router
from app.api.records import router as records_router
from app.api.routes import router
from app.api.team import router as team_router
from app.api.platform import router as platform_router
from app.api.trips import router as trips_router
from app.api.two_step import router as two_step_router
from app.api.password_reset import router as password_reset_router
from app.api.usage import router as usage_router
from app.alerts.runner import run_forever
from app.core.config import get_settings
from app.core.limits import BodyLimit, refused_form
from app.engine.runner import run_forever as run_engine_forever
from app.roads.runner import run_forever as run_roads_forever
from app.usage.runner import run_forever as run_usage_forever

settings = get_settings()
settings.assert_production_safe()



@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Runs the background speed check, daily distance figures, last roads and repeated engine commands while the backend
    is up (not in demo mode, not when ALERTS_ENABLED=false)."""
    s = get_settings()
    jobs = ((run_forever, run_usage_forever, run_roads_forever, run_engine_forever)
            if s.alerts_enabled and not s.demo_mode else ())
    tasks = [asyncio.create_task(job()) for job in jobs]
    yield
    for task in tasks:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Intrafleet Tech API", version="0.1.0", lifespan=lifespan)
app.add_exception_handler(RequestValidationError, refused_form)
app.add_middleware(BodyLimit)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],  # explicit list, no "*"
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(router, prefix="/api/v1")
app.include_router(records_router, prefix="/api/v1")
app.include_router(two_step_router, prefix="/api/v1")
app.include_router(password_reset_router, prefix="/api/v1")
app.include_router(team_router, prefix="/api/v1")
app.include_router(trips_router, prefix="/api/v1")
app.include_router(platform_router, prefix="/api/v1")
app.include_router(alerts_router, prefix="/api/v1")
app.include_router(zones_router, prefix="/api/v1")
app.include_router(usage_router, prefix="/api/v1")
app.include_router(engine_router, prefix="/api/v1")


@app.get("/health", tags=["ops"])
def health():
    return {"status": "ok"}
