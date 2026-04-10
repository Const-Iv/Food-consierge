"""Ranking weights editor — read/write weights from config table."""

import json
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

import aiosqlite
from bot.db.database import get_db_path
from bot.services.ranking import DEFAULT_WEIGHTS
from dashboard.auth import require_role

router = APIRouter(dependencies=[Depends(require_role("admin"))])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))

CONFIG_KEY = "ranking_weights"


async def _load_weights() -> tuple[dict, str | None]:
    """Load weights from config table, fall back to DEFAULT_WEIGHTS."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT value, updated_at FROM config WHERE key = ?", (CONFIG_KEY,)
        ) as cur:
            row = await cur.fetchone()
    if row and row["value"]:
        try:
            saved = json.loads(row["value"])
            # Merge with defaults to handle any new keys added in code
            merged = dict(DEFAULT_WEIGHTS)
            merged.update({k: float(v) for k, v in saved.items() if k in merged})
            return merged, row["updated_at"]
        except Exception:
            pass
    return dict(DEFAULT_WEIGHTS), None


@router.get("/ranking", response_class=HTMLResponse)
async def ranking_weights_page(request: Request, saved: str = ""):
    weights, updated_at = await _load_weights()
    return templates.TemplateResponse("ranking_weights.html", {
        "request": request,
        "weights": weights,
        "defaults": DEFAULT_WEIGHTS,
        "updated_at": updated_at,
        "saved": saved == "1",
    })


@router.post("/ranking")
async def ranking_weights_save(request: Request):
    form = await request.form()
    new_weights = {}
    for key in DEFAULT_WEIGHTS:
        val_str = form.get(key, "")
        try:
            new_weights[key] = round(float(val_str), 4)
        except (ValueError, TypeError):
            new_weights[key] = DEFAULT_WEIGHTS[key]

    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "INSERT INTO config (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP",
            (CONFIG_KEY, json.dumps(new_weights)),
        )
        await db.commit()

    return RedirectResponse(url="/ranking?saved=1", status_code=303)


@router.get("/ranking/reset")
async def ranking_weights_reset():
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("DELETE FROM config WHERE key = ?", (CONFIG_KEY,))
        await db.commit()
    return RedirectResponse(url="/ranking?saved=1", status_code=303)
