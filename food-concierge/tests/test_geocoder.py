import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.mark.asyncio
async def test_geocode_returns_coords():
    mock_response = MagicMock()
    mock_response.json = MagicMock(return_value=[
        {"lat": "58.6036", "lon": "49.6680", "display_name": "Киров, Россия"}
    ])
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.get = AsyncMock(return_value=mock_response)

    with patch("bot.services.geocoder.httpx.AsyncClient", return_value=mock_client):
        from bot.services.geocoder import geocode_address
        result = await geocode_address("Киров")

    assert result is not None
    lat, lon, display = result
    assert abs(lat - 58.6036) < 0.01
    assert abs(lon - 49.6680) < 0.01
    assert "Киров" in display


@pytest.mark.asyncio
async def test_geocode_rejects_outside_kirov_bbox():
    mock_response = MagicMock()
    mock_response.json = MagicMock(return_value=[
        {"lat": "55.7558", "lon": "37.6173", "display_name": "Москва, Россия"}
    ])
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.get = AsyncMock(return_value=mock_response)

    with patch("bot.services.geocoder.httpx.AsyncClient", return_value=mock_client):
        from bot.services.geocoder import geocode_address
        result = await geocode_address("Москва")

    assert result is None


@pytest.mark.asyncio
async def test_geocode_returns_none_on_empty():
    mock_response = MagicMock()
    mock_response.json = MagicMock(return_value=[])
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.get = AsyncMock(return_value=mock_response)

    with patch("bot.services.geocoder.httpx.AsyncClient", return_value=mock_client):
        from bot.services.geocoder import geocode_address
        result = await geocode_address("xyzblablabla_nonexistent")

    assert result is None


@pytest.mark.asyncio
async def test_geocode_returns_none_on_exception():
    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.get = AsyncMock(side_effect=Exception("Network error"))

    with patch("bot.services.geocoder.httpx.AsyncClient", return_value=mock_client):
        from bot.services.geocoder import geocode_address
        result = await geocode_address("anything")

    assert result is None
