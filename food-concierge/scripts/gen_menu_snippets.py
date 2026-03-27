#!/usr/bin/env python3
"""
Generate review_snippet from dishes_json for venues without snippet.

Usage:
  python scripts/gen_menu_snippets.py [--dry-run] [--limit N]

Env:
  DB_PATH               — path to FC SQLite
  CLAUDE_PROXY_BASE_URL — Claude proxy endpoint
  CLAUDE_PROXY_API_KEY  — Claude proxy key
"""
import asyncio
import json
import os
import sys

import aiosqlite
import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DB_PATH = os.environ.get("DB_PATH", "data/food_concierge.db")
CLAUDE_URL = os.environ.get("CLAUDE_PROXY_BASE_URL", "http://127.0.0.1:8001/api/v1/claude")
CLAUDE_KEY = os.environ.get("CLAUDE_PROXY_API_KEY", "")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-4-5-20251001")


async def generate_snippet(venue_name: str, dishes: list[dict]) -> str:
    by_cat: dict[str, list[str]] = {}
    for d in dishes[:60]:
        cat = d.get("category") or "Прочее"
        name = d.get("name", "")
        if name:
            by_cat.setdefault(cat, []).append(name)

    lines = []
    for cat, items in list(by_cat.items())[:10]:
        lines.append(f"  {cat}: {', '.join(items[:5])}")

    prompt = (
        f"Ресторан «{venue_name}». Меню:\n" + "\n".join(lines) + "\n\n"
        "На основе меню — выдели 2-3 главных «must-try» этого заведения. "
        "Коротко через запятую (до 80 символов). "
        "Только конкретные блюда/напитки/особенности, без слов 'атмосфера', 'обслуживание'. "
        "Пример: «хинкали, хачапури, домашние вина» или «бургеры, крылья BBQ, крафтовое пиво». "
        "Ответь ТОЛЬКО списком."
    )

    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                resp = await client.post(
                    f"{CLAUDE_URL}/chat",
                    headers={"X-Claude-Key": CLAUDE_KEY},
                    json={"prompt": prompt, "model": CLAUDE_MODEL, "max_tokens": 80},
                )
            resp.raise_for_status()
            data = resp.json()
            # proxy returns {"content": "..."} (ClaudeChatResponse schema)
            text = data.get("content") or data.get("text") or ""
            if isinstance(text, list):
                text = text[0].get("text", "") if text else ""
            return text.strip().strip('"').strip("«»")[:120]
        except Exception as e:
            if attempt < 2:
                await asyncio.sleep(3)
            else:
                print(f"    error: {e}")
    return ""


async def main():
    dry_run = "--dry-run" in sys.argv
    limit = None
    for i, arg in enumerate(sys.argv):
        if arg == "--limit" and i + 1 < len(sys.argv):
            limit = int(sys.argv[i + 1])

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA busy_timeout=10000")
        cur = await db.execute(
            "SELECT id, name, dishes_json FROM venues "
            "WHERE (review_snippet IS NULL OR review_snippet = '') "
            "AND dishes_json IS NOT NULL AND LENGTH(dishes_json) > 20 ORDER BY id"
        )
        rows = await cur.fetchall()

    if limit:
        rows = rows[:limit]

    print(f"Venues to process: {len(rows)}")
    updated = 0

    for row in rows:
        vid, name = row["id"], row["name"]
        try:
            dishes = json.loads(row["dishes_json"] or "[]")
        except Exception:
            dishes = []
        if not dishes:
            continue

        print(f"[{vid}] {name} ({len(dishes)} блюд)...", end=" ", flush=True)
        snippet = await generate_snippet(name, dishes)
        print(f"«{snippet}»" if snippet else "(пусто)")

        if not dry_run and snippet:
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute("PRAGMA busy_timeout=10000")
                await db.execute(
                    "UPDATE venues SET review_snippet = ? WHERE id = ?", (snippet, vid)
                )
                await db.commit()
            updated += 1
        await asyncio.sleep(0.5)

    print(f"\nГотово. Обновлено {updated} сниппетов.")


if __name__ == "__main__":
    asyncio.run(main())
