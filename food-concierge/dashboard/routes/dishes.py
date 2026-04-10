"""Dish intelligence module — list, create, edit, suppress dishes with allergen/nutrition filters."""

import json
from fastapi import APIRouter, Depends, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

import aiosqlite
from bot.db.database import get_db_path
from bot.db.audit import log_audit
from dashboard.auth import require_role

router = APIRouter(dependencies=[Depends(require_role("admin", "operator"))])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


@router.get("/dishes", response_class=HTMLResponse)
async def dishes_list(
    request: Request,
    venue_id: int | None = None,
    missing_allergens: str | None = None,
    missing_nutrition: str | None = None,
    page: int = 1,
):
    """Filtered dish list."""
    per_page = 50
    offset = (page - 1) * per_page

    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row

        conditions = ["d.is_available = 1"]
        params = []

        if venue_id:
            conditions.append("d.venue_id = ?")
            params.append(venue_id)
        if missing_allergens == "1":
            conditions.append("(d.allergens IS NULL OR d.allergens = '[]' OR d.allergens = '')")
        if missing_nutrition == "1":
            conditions.append("d.kcal IS NULL")

        where = " AND ".join(conditions)

        # Count
        async with db.execute(
            f"SELECT COUNT(*) FROM dishes d WHERE {where}", params
        ) as cur:
            total = (await cur.fetchone())[0]

        # Fetch
        query = f"""
            SELECT d.*, v.name as venue_name,
                CASE WHEN d.allergens IS NULL OR d.allergens = '[]' OR d.allergens = '' THEN 0 ELSE 1 END as has_allergens,
                CASE WHEN d.kcal IS NOT NULL THEN 1 ELSE 0 END as has_nutrition
            FROM dishes d
            JOIN venues v ON v.id = d.venue_id
            WHERE {where}
            ORDER BY has_allergens ASC, d.updated_at DESC
            LIMIT ? OFFSET ?
        """
        async with db.execute(query, params + [per_page, offset]) as cur:
            dishes = [dict(r) for r in await cur.fetchall()]

        # Venue list for filter dropdown
        async with db.execute(
            "SELECT id, name FROM venues WHERE is_active = 1 ORDER BY name"
        ) as cur:
            venue_options = [dict(r) for r in await cur.fetchall()]

    total_pages = max(1, (total + per_page - 1) // per_page)

    return templates.TemplateResponse("dishes.html", {
        "request": request,
        "dishes": dishes,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "venue_options": venue_options,
        "filters": {
            "venue_id": venue_id or "",
            "missing_allergens": missing_allergens or "",
            "missing_nutrition": missing_nutrition or "",
        },
    })


@router.get("/dishes/create", response_class=HTMLResponse)
async def dish_create_form(request: Request, venue_id: int | None = None):
    """Form to create a new dish."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT id, name FROM venues WHERE is_active = 1 ORDER BY name"
        ) as cur:
            venue_options = [dict(r) for r in await cur.fetchall()]

    dish = {
        "id": None, "name": "", "description": "", "category": "",
        "price": None, "kcal": None, "protein_g": None, "fat_g": None,
        "carbs_g": None, "allergens_list": [], "tags_list": [],
        "venue_id": venue_id or "", "venue_name": "",
    }
    return templates.TemplateResponse("dish_edit.html", {
        "request": request,
        "dish": dish,
        "is_new": True,
        "venue_options": venue_options,
    })


@router.post("/dishes/create")
async def dish_create_save(
    request: Request,
    venue_id: int = Form(...),
    name: str = Form(...),
    description: str = Form(""),
    category: str = Form(""),
    price: str = Form(""),
    kcal: str = Form(""),
    protein_g: str = Form(""),
    fat_g: str = Form(""),
    carbs_g: str = Form(""),
    allergens: str = Form(""),
    tags: str = Form(""),
):
    """Create a new dish."""
    allergens_json = json.dumps(
        [a.strip() for a in allergens.split(",") if a.strip()],
        ensure_ascii=False,
    ) if allergens.strip() else "[]"
    tags_json_val = json.dumps(
        [t.strip() for t in tags.split(",") if t.strip()],
        ensure_ascii=False,
    ) if tags.strip() else "[]"

    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute("""
            INSERT INTO dishes (venue_id, name, description, category, price,
                                kcal, protein_g, fat_g, carbs_g,
                                allergens, tags, is_available)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
        """, (
            venue_id, name, description or None, category or None,
            float(price) if price else None,
            float(kcal) if kcal else None,
            float(protein_g) if protein_g else None,
            float(fat_g) if fat_g else None,
            float(carbs_g) if carbs_g else None,
            allergens_json, tags_json_val,
        ))
        new_id = cur.lastrowid
        await db.commit()
    await log_audit("create", "dish", new_id,
                    new_value={"name": name, "venue_id": venue_id}, actor="admin")
    return RedirectResponse(url=f"/dishes/{new_id}/edit", status_code=303)


@router.get("/dishes/{dish_id}/edit", response_class=HTMLResponse)
async def dish_edit_form(request: Request, dish_id: int):
    """Edit form for a dish."""
    async with aiosqlite.connect(get_db_path()) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""
            SELECT d.*, v.name as venue_name
            FROM dishes d
            JOIN venues v ON v.id = d.venue_id
            WHERE d.id = ?
        """, (dish_id,)) as cur:
            dish = await cur.fetchone()

        if not dish:
            return HTMLResponse("<h1>Dish not found</h1>", status_code=404)

        dish = dict(dish)

        # Parse JSON fields
        for field in ("allergens", "tags"):
            val = dish.get(field)
            if val:
                try:
                    dish[field + "_list"] = json.loads(val)
                except (json.JSONDecodeError, TypeError):
                    dish[field + "_list"] = []
            else:
                dish[field + "_list"] = []

    return templates.TemplateResponse("dish_edit.html", {
        "request": request,
        "dish": dish,
        "is_new": False,
        "venue_options": [],
    })


@router.post("/dishes/{dish_id}/edit")
async def dish_edit_save(
    request: Request,
    dish_id: int,
    name: str = Form(...),
    description: str = Form(""),
    category: str = Form(""),
    price: str = Form(""),
    kcal: str = Form(""),
    protein_g: str = Form(""),
    fat_g: str = Form(""),
    carbs_g: str = Form(""),
    allergens: str = Form(""),
    tags: str = Form(""),
):
    """Save dish edits."""
    allergens_json = json.dumps(
        [a.strip() for a in allergens.split(",") if a.strip()],
        ensure_ascii=False,
    ) if allergens.strip() else "[]"

    tags_json_val = json.dumps(
        [t.strip() for t in tags.split(",") if t.strip()],
        ensure_ascii=False,
    ) if tags.strip() else "[]"

    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("""
            UPDATE dishes SET
                name = ?, description = ?, category = ?, price = ?,
                kcal = ?, protein_g = ?, fat_g = ?, carbs_g = ?,
                allergens = ?, tags = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (
            name, description or None, category or None,
            float(price) if price else None,
            float(kcal) if kcal else None,
            float(protein_g) if protein_g else None,
            float(fat_g) if fat_g else None,
            float(carbs_g) if carbs_g else None,
            allergens_json, tags_json_val,
            dish_id,
        ))
        await db.commit()
    await log_audit("edit", "dish", dish_id,
                    new_value={"name": name, "allergens": allergens_json}, actor="admin")
    return RedirectResponse(url=f"/dishes/{dish_id}/edit", status_code=303)


@router.post("/dishes/{dish_id}/suppress")
async def dish_suppress(dish_id: int):
    """Mark dish as unavailable."""
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            "UPDATE dishes SET is_available = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (dish_id,),
        )
        await db.commit()
    await log_audit("suppress", "dish", dish_id, actor="admin")
    return RedirectResponse(url="/dishes", status_code=303)
