import asyncio
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient

from shtab_core import health
from shtab_core.main import create_app


@pytest.mark.parametrize(
    "database,cache", [(True, True), (False, True), (True, False), (False, False)]
)
async def test_readiness(monkeypatch, database, cache):
    monkeypatch.setattr(health, "database_ready", AsyncMock(return_value=database))
    monkeypatch.setattr(health, "redis_ready", AsyncMock(return_value=cache))
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        response = await client.get("/api/health")

    ready = database and cache
    assert response.status_code == (200 if ready else 503)
    assert response.json() == {
        "status": "ok" if ready else "unavailable",
        "postgresql": database,
        "redis": cache,
    }


async def test_driver_error_and_timeout(monkeypatch):
    monkeypatch.setattr(health, "TIMEOUT_SECONDS", 0.01)
    assert not await health.probe(AsyncMock(side_effect=OSError("private"))())
    assert not await health.probe(asyncio.sleep(1, result=True))
