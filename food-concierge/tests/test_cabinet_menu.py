"""
Tests for dish query functions (Task 6: Menu management).
"""
import pytest
import aiosqlite


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    monkeypatch.setenv("DB_PATH", db_path)
    monkeypatch.setenv("TELEGRAM_TOKEN", "dummy")
    monkeypatch.setenv("CLAUDE_PROXY_API_KEY", "dummy")
    import importlib
    import bot.db.database as db_mod
    importlib.reload(db_mod)
    return db_path


async def _seed_venue(db_path: str) -> int:
    """Insert a venue and return its id."""
    async with aiosqlite.connect(db_path) as db:
        cur = await db.execute(
            "INSERT INTO venues (name, address, is_active) VALUES (?, ?, 1)",
            ("Test Bistro", "ул. Тестовая, 1"),
        )
        venue_id = cur.lastrowid
        await db.commit()
    return venue_id


@pytest.mark.asyncio
async def test_get_dishes_empty(tmp_db):
    """get_venue_dishes returns empty list for a venue with no dishes."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import get_venue_dishes
    dishes = await get_venue_dishes(venue_id)
    assert dishes == []


@pytest.mark.asyncio
async def test_create_dish(tmp_db):
    """create_dish inserts a dish and returns a valid integer id."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_dish, get_dish_by_id
    dish_id = await create_dish(
        venue_id=venue_id,
        name="Борщ",
        price=350.0,
        category="Первые блюда",
        description="Классический борщ со сметаной",
        kcal=210.0,
    )

    assert isinstance(dish_id, int)
    assert dish_id > 0

    dish = await get_dish_by_id(dish_id)
    assert dish is not None
    assert dish["name"] == "Борщ"
    assert dish["price"] == 350.0
    assert dish["category"] == "Первые блюда"
    assert dish["kcal"] == 210.0
    assert dish["venue_id"] == venue_id


@pytest.mark.asyncio
async def test_update_dish(tmp_db):
    """update_dish modifies only allowed fields."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_dish, update_dish, get_dish_by_id
    dish_id = await create_dish(
        venue_id=venue_id,
        name="Пицца Маргарита",
        price=490.0,
        category="Пицца",
    )

    await update_dish(
        dish_id,
        name="Пицца Маргарита (большая)",
        price=690.0,
        description="С томатами и моцареллой",
        is_available=0,
    )

    dish = await get_dish_by_id(dish_id)
    assert dish["name"] == "Пицца Маргарита (большая)"
    assert dish["price"] == 690.0
    assert dish["description"] == "С томатами и моцареллой"
    assert dish["is_available"] == 0


@pytest.mark.asyncio
async def test_update_dish_unknown_fields_ignored(tmp_db):
    """update_dish silently ignores fields not in the allowed set."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_dish, update_dish, get_dish_by_id
    dish_id = await create_dish(
        venue_id=venue_id,
        name="Стейк",
        price=1200.0,
        category="Горячее",
    )

    # Should not raise even with unknown kwargs
    await update_dish(dish_id, name="Стейк Рибай", nonexistent_column="boom")

    dish = await get_dish_by_id(dish_id)
    assert dish["name"] == "Стейк Рибай"


@pytest.mark.asyncio
async def test_hide_dish(tmp_db):
    """set_dish_hidden toggles is_hidden flag correctly."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_dish, set_dish_hidden, get_dish_by_id
    dish_id = await create_dish(
        venue_id=venue_id,
        name="Десерт",
        price=150.0,
        category="Десерты",
    )

    # Initially not hidden
    dish = await get_dish_by_id(dish_id)
    assert dish["is_hidden"] == 0

    await set_dish_hidden(dish_id, True)
    dish = await get_dish_by_id(dish_id)
    assert dish["is_hidden"] == 1

    await set_dish_hidden(dish_id, False)
    dish = await get_dish_by_id(dish_id)
    assert dish["is_hidden"] == 0


@pytest.mark.asyncio
async def test_delete_dish(tmp_db):
    """delete_dish removes the dish from the database."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_dish, delete_dish, get_dish_by_id
    dish_id = await create_dish(
        venue_id=venue_id,
        name="Временное блюдо",
        price=99.0,
        category="Прочее",
    )

    await delete_dish(dish_id)
    dish = await get_dish_by_id(dish_id)
    assert dish is None


@pytest.mark.asyncio
async def test_get_dishes_with_category_filter(tmp_db):
    """get_venue_dishes filters by category correctly."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_dish, get_venue_dishes
    await create_dish(venue_id=venue_id, name="Суп", price=200.0, category="Первые")
    await create_dish(venue_id=venue_id, name="Котлета", price=300.0, category="Вторые")
    await create_dish(venue_id=venue_id, name="Борщ", price=250.0, category="Первые")

    first_dishes = await get_venue_dishes(venue_id, category="Первые")
    assert len(first_dishes) == 2
    assert all(d["category"] == "Первые" for d in first_dishes)

    all_dishes = await get_venue_dishes(venue_id)
    assert len(all_dishes) == 3


@pytest.mark.asyncio
async def test_get_venue_dish_categories(tmp_db):
    """get_venue_dish_categories returns sorted distinct categories."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_dish, get_venue_dish_categories
    await create_dish(venue_id=venue_id, name="А", price=100.0, category="Горячее")
    await create_dish(venue_id=venue_id, name="Б", price=200.0, category="Закуски")
    await create_dish(venue_id=venue_id, name="В", price=300.0, category="Горячее")
    await create_dish(venue_id=venue_id, name="Г", price=400.0, category=None)

    cats = await get_venue_dish_categories(venue_id)
    assert "Горячее" in cats
    assert "Закуски" in cats
    assert None not in cats
    assert cats == sorted(cats)


@pytest.mark.asyncio
async def test_bulk_dishes_action_hide(tmp_db):
    """bulk_dishes_action hide sets is_hidden=1 for selected dishes."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_dish, bulk_dishes_action, get_dish_by_id
    id1 = await create_dish(venue_id=venue_id, name="Блюдо 1", price=100.0, category="A")
    id2 = await create_dish(venue_id=venue_id, name="Блюдо 2", price=200.0, category="A")
    id3 = await create_dish(venue_id=venue_id, name="Блюдо 3", price=300.0, category="A")

    await bulk_dishes_action([id1, id2], "hide", venue_id=venue_id)

    assert (await get_dish_by_id(id1))["is_hidden"] == 1
    assert (await get_dish_by_id(id2))["is_hidden"] == 1
    assert (await get_dish_by_id(id3))["is_hidden"] == 0


@pytest.mark.asyncio
async def test_bulk_dishes_action_delete(tmp_db):
    """bulk_dishes_action delete removes selected dishes."""
    from bot.db.database import init_db
    await init_db()
    venue_id = await _seed_venue(tmp_db)

    from bot.db.cabinet_queries import create_dish, bulk_dishes_action, get_dish_by_id, get_venue_dishes
    id1 = await create_dish(venue_id=venue_id, name="Удалить", price=100.0, category="X")
    id2 = await create_dish(venue_id=venue_id, name="Оставить", price=200.0, category="X")

    await bulk_dishes_action([id1], "delete", venue_id=venue_id)

    assert await get_dish_by_id(id1) is None
    assert await get_dish_by_id(id2) is not None


@pytest.mark.asyncio
async def test_bulk_dishes_action_empty_list(tmp_db):
    """bulk_dishes_action with empty list does nothing and does not raise."""
    from bot.db.database import init_db
    await init_db()

    from bot.db.cabinet_queries import bulk_dishes_action
    # Should complete without error
    await bulk_dishes_action([], "delete")
