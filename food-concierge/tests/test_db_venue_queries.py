import pytest
import sys


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    monkeypatch.setenv("DB_PATH", db_path)
    monkeypatch.setenv("TELEGRAM_TOKEN", "dummy")
    monkeypatch.setenv("CLAUDE_PROXY_API_KEY", "dummy")
    # Remove cached config so it re-reads env vars on next import
    sys.modules.pop("config", None)
    import config
    monkeypatch.setattr(config, "DB_PATH", db_path)
    # Also patch database module's own reference to config
    import bot.db.database as db_module
    monkeypatch.setattr(db_module, "config", config)
    db_module._db_path = None
    return db_path


@pytest.mark.asyncio
async def test_upsert_venue_creates_new(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import upsert_venue
    await init_db()
    venue_id = await upsert_venue(
        name="Тест Кафе",
        address="ул. Ленина, 1",
        lat=58.6,
        lon=49.6,
        cuisine="европейская",
        avg_check=800,
        phone="+7 (8332) 11-22-33",
        maps_url="https://2gis.ru/kirov/firm/123",
        dishes_json='[{"name": "Борщ", "price": 250}]',
    )
    assert isinstance(venue_id, int)
    assert venue_id > 0


@pytest.mark.asyncio
async def test_upsert_venue_updates_existing(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import upsert_venue, get_venue_count
    await init_db()
    await upsert_venue(
        name="Тест Кафе",
        address="ул. Ленина, 1",
        lat=58.6,
        lon=49.6,
        cuisine="европейская",
        avg_check=800,
        phone="+7 (8332) 11-22-33",
        maps_url="https://2gis.ru/kirov/firm/123",
        dishes_json="[]",
    )
    await upsert_venue(
        name="Тест Кафе",
        address="ул. Ленина, 1",
        lat=58.6,
        lon=49.6,
        cuisine="европейская",
        avg_check=900,
        phone="+7 (8332) 11-22-33",
        maps_url="https://2gis.ru/kirov/firm/123",
        dishes_json='[{"name": "Борщ", "price": 300}]',
    )
    count = await get_venue_count()
    assert count == 1  # no duplicate


@pytest.mark.asyncio
async def test_get_venues_without_menu(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import upsert_venue, get_venues_without_menu
    await init_db()
    await upsert_venue(
        name="С меню",
        address="ул. Ленина, 1",
        lat=58.6, lon=49.6,
        cuisine="итальянская", avg_check=1000,
        phone=None, maps_url="https://2gis.ru/kirov/firm/1",
        dishes_json='[{"name": "Пицца", "price": 500}]',
    )
    await upsert_venue(
        name="Без меню",
        address="ул. Карла Маркса, 2",
        lat=58.61, lon=49.61,
        cuisine="азиатская", avg_check=700,
        phone=None, maps_url="https://2gis.ru/kirov/firm/2",
        dishes_json="[]",
    )
    without_menu = await get_venues_without_menu()
    assert len(without_menu) == 1
    assert without_menu[0]["name"] == "Без меню"


@pytest.mark.asyncio
async def test_get_venue_count(tmp_db):
    from bot.db.database import init_db
    from bot.db.queries import upsert_venue, get_venue_count
    await init_db()
    assert await get_venue_count() == 0
    await upsert_venue(
        name="Кафе А", address="ул. А, 1",
        lat=58.6, lon=49.6, cuisine="европейская",
        avg_check=600, phone=None,
        maps_url="https://2gis.ru/kirov/firm/10",
        dishes_json="[]",
    )
    assert await get_venue_count() == 1
