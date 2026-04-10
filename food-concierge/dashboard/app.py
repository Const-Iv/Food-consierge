"""
FastAPI application: admin dashboard (SSR) + WebApp JSON API.
"""

import sys
import os
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

# Ensure the project root (food-concierge/) is on sys.path so that
# `import config` and `from bot.…` work correctly.
_project_root = str(Path(__file__).resolve().parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

import config  # noqa: E402
from bot.db.database import init_db  # noqa: E402

from dashboard.routes import metrics, review, menu, api, inspector, venues, dishes, audit, flags, readiness, ranking, users  # noqa: E402
from dashboard.routes import cabinet_auth, admin_auth  # noqa: E402
from dashboard.routes.cabinet import router as cabinet_router  # noqa: E402
from dashboard.routes.cabinet_menu import router as cabinet_menu_router  # noqa: E402
from dashboard.routes.cabinet_events import router as cabinet_events_router  # noqa: E402
from dashboard.routes.cabinet_integrations import router as cabinet_integrations_router  # noqa: E402
from dashboard.routes.cabinet_stats import router as cabinet_stats_router  # noqa: E402


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: initialise the SQLite database."""
    await init_db()
    yield


app = FastAPI(
    title="Food Concierge Dashboard",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS — allow everything for the WebApp frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount routers
app.include_router(metrics.router)
app.include_router(review.router)
app.include_router(menu.router)
app.include_router(api.router)
app.include_router(inspector.router)
app.include_router(venues.router)
app.include_router(dishes.router)
app.include_router(audit.router)
app.include_router(flags.router)
app.include_router(readiness.router)
app.include_router(ranking.router)
app.include_router(users.router)
app.include_router(admin_auth.router)
app.include_router(cabinet_auth.router)
app.include_router(cabinet_router)
app.include_router(cabinet_menu_router)
app.include_router(cabinet_events_router)
app.include_router(cabinet_integrations_router)
app.include_router(cabinet_stats_router)

# Mount uploads directory
os.makedirs(config.UPLOAD_DIR, exist_ok=True)
from starlette.staticfiles import StaticFiles as _StaticFiles  # noqa: E402
app.mount("/uploads", _StaticFiles(directory=config.UPLOAD_DIR), name="uploads")


@app.middleware("http")
async def redirect_unauthed(request, call_next):
    response = await call_next(request)
    if response.status_code == 401:
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/login", status_code=303)
    return response


@app.exception_handler(Exception)
async def debug_exception_handler(request, exc):
    import traceback
    tb = traceback.format_exc()
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(f"{type(exc).__name__}: {exc}\n\n{tb}", status_code=500)


@app.get("/")
async def root():
    """Redirect root to the dashboard page."""
    return RedirectResponse(url="/dashboard")


import os
_webapp_dist = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "webapp", "dist")
if os.path.exists(_webapp_dist):
    from fastapi.staticfiles import StaticFiles
    app.mount("/webapp", StaticFiles(directory=_webapp_dist, html=True), name="webapp")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "dashboard.app:app",
        host=config.DASHBOARD_HOST,
        port=config.DASHBOARD_PORT,
        reload=True,
    )
