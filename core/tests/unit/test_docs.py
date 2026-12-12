"""Swagger and the OpenAPI schema are for admins only."""

from unittest.mock import AsyncMock

import pytest
from fakes import SignIn, redis_stub
from httpx import ASGITransport, AsyncClient

from shtab_core.config import settings
from shtab_core.db import get_session_factory
from shtab_core.dependencies import get_plugin_loader
from shtab_core.main import app
from shtab_core.sessions import SessionStore, get_sessions


@pytest.fixture
async def env(session_factory):
    sessions = SessionStore(redis_stub())
    sign_in = SignIn(session_factory)
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_sessions] = lambda: sessions
    app.dependency_overrides[get_plugin_loader] = lambda: AsyncMock()
    transport = ASGITransport(app=app)

    async with (
        AsyncClient(transport=transport, base_url=settings.public_url) as admin,
        AsyncClient(transport=transport, base_url=settings.public_url) as member,
        AsyncClient(transport=transport, base_url=settings.public_url) as anonymous,
    ):
        await sign_in(admin)
        await admin.post("/api/setup", json={"organization_name": "Org"})
        await sign_in(member, "bob")
        yield admin, member, anonymous

    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)


async def test_admin_sees_swagger_and_schema(env):
    admin, _, _ = env
    page = await admin.get("/api/docs")
    assert page.status_code == 200 and "swagger-ui" in page.text
    schema = await admin.get("/api/openapi.json")
    assert schema.status_code == 200 and "/api/me" in schema.json()["paths"]


@pytest.mark.parametrize("path", ["/api/docs", "/api/openapi.json"])
async def test_member_is_forbidden_and_anonymous_unauthorized(env, path):
    _, member, anonymous = env
    assert (await member.get(path)).status_code == 403
    assert (await anonymous.get(path)).status_code == 401


async def test_anonymous_browser_navigation_redirects_to_login(env):
    _, _, anonymous = env
    path = "/api/docs?section=users"
    response = await anonymous.get(path, headers={"Sec-Fetch-Mode": "navigate"})
    assert response.status_code == 303
    assert response.headers["location"] == "/login?next=%2Fapi%2Fdocs%3Fsection%3Dusers"

    api_response = await anonymous.get(path, headers={"Sec-Fetch-Mode": "cors"})
    assert api_response.status_code == 401
    assert api_response.json() == {"detail": "Login required"}
