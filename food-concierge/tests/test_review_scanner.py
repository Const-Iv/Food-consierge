"""Tests for review_scanner service."""
import json
import sys

import pytest
import aiosqlite


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    monkeypatch.setenv("DB_PATH", db_path)
    monkeypatch.setenv("TELEGRAM_TOKEN", "dummy")
    monkeypatch.setenv("CLAUDE_PROXY_API_KEY", "dummy")
    sys.modules.pop("config", None)
    import config
    monkeypatch.setattr(config, "DB_PATH", db_path)
    import bot.db.database as db_module
    monkeypatch.setattr(db_module, "config", config)
    db_module._db_path = None
    return db_path


async def _insert_venue(db_path: str, **kwargs) -> int:
    """Helper to insert a venue and return its id."""
    defaults = {
        "name": "Test Venue",
        "address": "Test Address",
        "lat": 55.75,
        "lon": 37.62,
        "cuisine": "russian",
        "avg_check": 500,
        "phone": "+79991234567",
        "maps_url": "https://maps.example.com",
        "url_2gis": "https://2gis.example.com",
        "url_yandex": "https://yandex.example.com",
        "dishes_json": json.dumps([{"name": "Борщ", "price": 350}]),
        "rating_2gis": 4.5,
        "is_active": 1,
    }
    defaults.update(kwargs)

    columns = ", ".join(defaults.keys())
    placeholders = ", ".join("?" * len(defaults))
    values = list(defaults.values())

    async with aiosqlite.connect(db_path) as db:
        cursor = await db.execute(
            f"INSERT INTO venues ({columns}) VALUES ({placeholders})", values
        )
        await db.commit()
        return cursor.lastrowid


@pytest.mark.asyncio
async def test_scan_finds_broken_cta(tmp_db):
    """A venue with no CTA links should get a P0 broken_cta issue."""
    from bot.db.database import init_db
    from bot.services.review_scanner import scan_quality_issues, get_review_queue

    await init_db()

    venue_id = await _insert_venue(
        tmp_db,
        name="No CTA Venue",
        address="Somewhere 1",
        url_2gis=None,
        maps_url=None,
        url_yandex=None,
    )

    counts = await scan_quality_issues()

    assert "broken_cta" in counts
    assert counts["broken_cta"] >= 1

    queue = await get_review_queue(severity="P0")
    cta_issues = [r for r in queue if r["issue_type"] == "broken_cta" and r["entity_id"] == venue_id]
    assert len(cta_issues) == 1
    assert cta_issues[0]["severity"] == "P0"
    assert cta_issues[0]["status"] == "new"
    assert cta_issues[0]["venue_name"] == "No CTA Venue"


@pytest.mark.asyncio
async def test_scan_finds_missing_menu(tmp_db):
    """A venue with empty dishes_json should get a P1 missing_menu issue."""
    from bot.db.database import init_db
    from bot.services.review_scanner import scan_quality_issues, get_review_queue

    await init_db()

    venue_id = await _insert_venue(
        tmp_db,
        name="No Menu Venue",
        address="Somewhere 2",
        dishes_json=json.dumps([]),  # empty list
    )

    counts = await scan_quality_issues()

    assert "missing_menu" in counts
    assert counts["missing_menu"] >= 1

    queue = await get_review_queue(severity="P1")
    menu_issues = [r for r in queue if r["issue_type"] == "missing_menu" and r["entity_id"] == venue_id]
    assert len(menu_issues) == 1
    assert menu_issues[0]["severity"] == "P1"


@pytest.mark.asyncio
async def test_scan_skips_duplicates(tmp_db):
    """Running scan twice should not create duplicate issues."""
    from bot.db.database import init_db
    from bot.services.review_scanner import scan_quality_issues, get_review_queue

    await init_db()

    await _insert_venue(
        tmp_db,
        name="Dup Test Venue",
        address="Somewhere 3",
        phone=None,  # will trigger missing_phone P2
    )

    counts_first = await scan_quality_issues()
    counts_second = await scan_quality_issues()

    # Second scan should produce zero new entries for the same venue
    assert counts_second.get("missing_phone", 0) == 0

    # Verify there is exactly one entry in the queue for this venue's missing_phone
    all_issues = await get_review_queue()
    phone_issues = [
        r for r in all_issues
        if r["issue_type"] == "missing_phone" and r["venue_name"] == "Dup Test Venue"
    ]
    assert len(phone_issues) == 1
