import json
import pytest
from httpx import AsyncClient, ASGITransport


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def app_with_db(tmp_path, monkeypatch):
    import sys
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

    # Initialize DB explicitly (ASGITransport does not trigger lifespan)
    await db_module.init_db()

    from api.app import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.mark.anyio
async def test_auth_phone_creates_user(app_with_db):
    resp = await app_with_db.post(
        "/api/auth/phone",
        json={"phone": "+79001112233", "telegram_id": "9876543"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["phone"] == "+79001112233"
    assert data["is_new"] is True


@pytest.mark.anyio
async def test_auth_phone_idempotent(app_with_db):
    payload = {"phone": "+79001112233", "telegram_id": "9876543"}
    r1 = await app_with_db.post("/api/auth/phone", json=payload)
    r2 = await app_with_db.post("/api/auth/phone", json=payload)
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r2.json()["is_new"] is False


@pytest.mark.anyio
async def test_get_profile_404_unknown(app_with_db):
    resp = await app_with_db.get(
        "/api/profile", headers={"X-Telegram-User-Id": "0000000"}
    )
    assert resp.status_code == 404


@pytest.mark.anyio
async def test_get_profile_returns_data(app_with_db):
    await app_with_db.post(
        "/api/auth/phone",
        json={"phone": "+79005551122", "telegram_id": "1111111"},
    )
    resp = await app_with_db.get(
        "/api/profile", headers={"X-Telegram-User-Id": "1111111"}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["phone"] == "+79005551122"
    assert "preferred_cuisines" in data
    assert "work_address" in data
    assert "profile_notes" in data


@pytest.mark.anyio
async def test_put_profile_updates_fields(app_with_db):
    await app_with_db.post(
        "/api/auth/phone",
        json={"phone": "+79002223344", "telegram_id": "2222222"},
    )
    resp = await app_with_db.put(
        "/api/profile",
        headers={"X-Telegram-User-Id": "2222222"},
        json={
            "preferred_cuisines": ["итальянская", "японская"],
            "restrictions": ["без молочки"],
            "consent_terms": 1,
            "consent_data": 1,
            "profile_notes": "Работаю у метро Невский",
        },
    )
    assert resp.status_code == 200

    profile = await app_with_db.get(
        "/api/profile", headers={"X-Telegram-User-Id": "2222222"}
    )
    data = profile.json()
    assert "итальянская" in data["preferred_cuisines"]
    assert data["consent_terms"] == 1
    assert data["profile_notes"] == "Работаю у метро Невский"


@pytest.mark.anyio
async def test_parse_profile_endpoint(app_with_db, monkeypatch):
    from bot.services import profile_parser
    from bot.services.profile_parser import ParsedProfile

    async def mock_parse(text):
        return ParsedProfile(
            restrictions=["no_dairy"],
            cuisines=["italian"],
            work_address="Невский пр., 1",
        )

    monkeypatch.setattr(profile_parser, "parse_profile_text", mock_parse)

    # Register user first so auth header is valid
    await app_with_db.post(
        "/api/auth/phone",
        json={"phone": "+79007778899", "telegram_id": "3333333"},
    )

    resp = await app_with_db.post(
        "/api/profile/parse",
        headers={"X-Telegram-User-Id": "3333333"},
        json={"text": "не ем молочку, работаю на Невском"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "no_dairy" in data["restrictions"]
    assert data["work_address"] == "Невский пр., 1"
