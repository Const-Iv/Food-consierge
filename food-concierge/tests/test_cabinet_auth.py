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

@pytest.mark.asyncio
async def test_venue_owners_table_exists(tmp_db):
    from bot.db.database import init_db
    await init_db()
    async with aiosqlite.connect(tmp_db) as db:
        async with db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='venue_owners'"
        ) as cur:
            row = await cur.fetchone()
    assert row is not None

@pytest.mark.asyncio
async def test_venue_integrations_table_exists(tmp_db):
    from bot.db.database import init_db
    await init_db()
    async with aiosqlite.connect(tmp_db) as db:
        async with db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='venue_integrations'"
        ) as cur:
            row = await cur.fetchone()
    assert row is not None

# ── Auth query tests ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_register_venue_owner(tmp_db):
    """Register a new venue owner; verify the user exists with role venue_owner."""
    from bot.db.database import init_db
    from bot.db.cabinet_queries import register_venue_owner, get_venue_owner_by_email

    await init_db()
    user_id = await register_venue_owner("owner@example.com", "secret123")
    assert isinstance(user_id, int)
    assert user_id > 0

    user = await get_venue_owner_by_email("owner@example.com")
    assert user is not None
    assert user["role"] == "venue_owner"
    assert user["email"] == "owner@example.com"
    # Password must be stored hashed, not plaintext
    assert user["password_hash"] != "secret123"
    assert user["password_hash"].startswith("$2b$") or user["password_hash"].startswith("$2a$")


@pytest.mark.asyncio
async def test_register_duplicate_email(tmp_db):
    """Registering with the same email twice must raise ValueError."""
    from bot.db.database import init_db
    from bot.db.cabinet_queries import register_venue_owner

    await init_db()
    await register_venue_owner("dup@example.com", "pass1234")

    with pytest.raises(ValueError):
        await register_venue_owner("dup@example.com", "other_pass")


@pytest.mark.asyncio
async def test_verify_password(tmp_db):
    """Correct password returns the user dict; wrong password returns None."""
    from bot.db.database import init_db
    from bot.db.cabinet_queries import register_venue_owner, verify_venue_owner_password

    await init_db()
    await register_venue_owner("verify@example.com", "correct_pass")

    user = await verify_venue_owner_password("verify@example.com", "correct_pass")
    assert user is not None
    assert user["email"] == "verify@example.com"

    no_user = await verify_venue_owner_password("verify@example.com", "wrong_pass")
    assert no_user is None
