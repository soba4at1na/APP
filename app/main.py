import asyncio
import contextlib
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.core.automation import process_all_automations
from app.core.db import init_db
from app.core.integrity import ensure_integrity_baseline
from app.core.security import ensure_security_settings_seeded
from app.core.threat_intel import ensure_threat_feeds_initialized
from app.routers import admin, auth, dashboard, documents, friends, meta, notifications, org, profile, reports, security, tasks, wall

BASE_DIR = Path(__file__).resolve().parent.parent
AUTOMATION_INTERVAL_SECONDS = 45

app = FastAPI(title="Corporate Portal")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "static")), name="static")
app.mount("/files", StaticFiles(directory=str(BASE_DIR / "data" / "uploads")), name="files")
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


async def automation_worker(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        process_all_automations()
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=AUTOMATION_INTERVAL_SECONDS)
        except asyncio.TimeoutError:
            continue


@app.on_event("startup")
async def on_startup() -> None:
    init_db()
    ensure_security_settings_seeded()
    ensure_integrity_baseline()
    ensure_threat_feeds_initialized()
    process_all_automations()
    stop_event = asyncio.Event()
    app.state.automation_stop_event = stop_event
    app.state.automation_task = asyncio.create_task(automation_worker(stop_event))


@app.on_event("shutdown")
async def on_shutdown() -> None:
    stop_event = getattr(app.state, "automation_stop_event", None)
    worker_task = getattr(app.state, "automation_task", None)
    if stop_event:
        stop_event.set()
    if worker_task:
        with contextlib.suppress(asyncio.TimeoutError, asyncio.CancelledError):
            await asyncio.wait_for(worker_task, timeout=5)
        if not worker_task.done():
            worker_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await worker_task


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request=request, name="index.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(dashboard.router)
app.include_router(wall.router)
app.include_router(tasks.router)
app.include_router(documents.router)
app.include_router(admin.router)
app.include_router(security.router)
app.include_router(meta.router)
app.include_router(friends.router)
app.include_router(org.router)
app.include_router(notifications.router)
app.include_router(reports.router)
