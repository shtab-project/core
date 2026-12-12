"""Disabling a user revokes sessions and MCP tokens."""

import uuid
from datetime import timedelta
from typing import cast

import pytest
from fakes import FakeRedis, SignIn
from httpx import ASGITransport, AsyncClient

from shtab_core.db import get_session_factory
from shtab_core.dependencies import get_plugin_loader
from shtab_core.exceptions import UnauthorizedError
from shtab_core.main import app
from shtab_core.mcp_auth import MCPAuth, McpStorage, get_mcp_tokens
from shtab_core.mcp_gateway import ActiveUsers
from shtab_core.sessions import SessionStore, get_sessions
from shtab_core.tokens import TokenType, issue_pair


@pytest.fixture
def fake_redis():
    return FakeRedis()


async def test_session_store_revokes_all_user_tokens(fake_redis):
    store = SessionStore(fake_redis)
    alice, bob = uuid.uuid4(), uuid.uuid4()
    first, second, other = issue_pair(alice), issue_pair(alice), issue_pair(bob)
    await store.revoke_user(alice)
    for pair in (first, second):
        for token, kind in (
            (pair.access_token, "access"),
            (pair.refresh_token, "refresh"),
        ):
            with pytest.raises(UnauthorizedError, match="revoked"):
                await store.authenticate(token, cast(TokenType, kind))
    assert (await store.authenticate(other.access_token, "access")).user_id == bob
    # Tokens issued after the revocation work again.
    assert await store.authenticate(issue_pair(alice).access_token, "access")


async def test_token_store_lists_revokes_and_rejects_forgery(fake_redis):
    tokens = McpStorage(fake_redis, ttl=timedelta(seconds=60))
    alice, bob = uuid.uuid4(), uuid.uuid4()
    first, second = (await tokens(alice)).value, (await tokens(alice)).value
    bobs = (await tokens(bob)).value
    first_id, second_id = tokens.token_id(first), tokens.token_id(second)
    assert {token.id for token in await tokens.list_for(alice)} == {first_id, second_id}
    assert await tokens.owner(first) == alice
    assert await tokens.owner(first[:-1] + ("A" if first[-1] != "A" else "B")) is None
    assert await tokens.owner("garbage") is None
    assert not await tokens.revoke(bob, first_id)
    assert await tokens.revoke(alice, first_id)
    assert await tokens.owner(first) is None
    assert [token.id for token in await tokens.list_for(alice)] == [second_id]
    await tokens.revoke_user(alice)
    assert await tokens.list_for(alice) == []
    assert await tokens.owner(bobs) == bob


@pytest.fixture
async def api(session_factory, fake_redis):
    sessions = SessionStore(fake_redis)
    tokens = McpStorage(fake_redis, ttl=timedelta(seconds=60))
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_sessions] = lambda: sessions
    app.dependency_overrides[get_mcp_tokens] = lambda: tokens
    app.dependency_overrides[get_plugin_loader] = lambda: None
    transport = ASGITransport(app=app)

    async with (
        AsyncClient(transport=transport, base_url="http://shtab.localhost") as admin,
        AsyncClient(transport=transport, base_url="http://shtab.localhost") as member,
    ):
        yield admin, member, SignIn(session_factory), tokens

    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)


async def test_disabling_user_revokes_access(api):
    admin, member, sign_in, tokens = api
    await sign_in(admin)
    await admin.post("/api/setup", json={"organization_name": "Org"})
    admin_id = (await admin.get("/api/me")).json()["user"]["id"]

    await sign_in(member, "bob")
    member_id = (await member.get("/api/me")).json()["user"]["id"]
    token = (await member.post("/api/me/mcp-tokens")).json()["token"]
    assert len((await member.get("/api/me/mcp-tokens")).json()) == 1
    verifier = MCPAuth(storage=tokens, is_active=ActiveUsers(app))
    access = await verifier.verify_token(token)
    assert access and access.subject == member_id

    # Regular users cannot disable anyone; admins cannot disable themselves.
    assert (
        await member.patch(f"/api/users/{admin_id}", json={"is_active": False})
    ).status_code == 403
    assert (
        await admin.patch(f"/api/users/{admin_id}", json={"is_active": False})
    ).status_code == 409

    response = await admin.patch(f"/api/users/{member_id}", json={"is_active": False})
    assert response.status_code == 200 and response.json()["is_active"] is False
    assert (await member.get("/api/me")).status_code == 401
    assert await verifier.verify_token(token) is None
    assert await tokens.list_for(uuid.UUID(member_id)) == []

    # Reactivation does not bring revoked credentials back.
    assert (
        await admin.patch(f"/api/users/{member_id}", json={"is_active": True})
    ).status_code == 200
    assert await verifier.verify_token(token) is None
    assert (await member.get("/api/me")).status_code == 401


async def test_token_routes_issue_list_and_revoke(api):
    _, member, sign_in, _ = api
    await sign_in(member, "bob")
    issued = await member.post("/api/me/mcp-tokens")
    assert issued.status_code == 201
    assert issued.headers["cache-control"] == "no-store"
    token_id = issued.json()["id"]
    listed = (await member.get("/api/me/mcp-tokens")).json()
    assert [token["id"] for token in listed] == [token_id]
    assert (await member.delete(f"/api/me/mcp-tokens/{token_id}")).status_code == 204
    assert (await member.delete(f"/api/me/mcp-tokens/{token_id}")).status_code == 404
    assert (await member.get("/api/me/mcp-tokens")).json() == []


async def test_disabled_admin_does_not_count_as_last_admin(api):
    admin, member, sign_in, _ = api
    await sign_in(admin)
    await admin.post("/api/setup", json={"organization_name": "Org"})
    admin_id = (await admin.get("/api/me")).json()["user"]["id"]
    await sign_in(member, "bob")
    member_id = (await member.get("/api/me")).json()["user"]["id"]
    assert (
        await admin.patch(f"/api/users/{member_id}", json={"is_admin": True})
    ).status_code == 200
    assert (
        await admin.patch(f"/api/users/{member_id}", json={"is_active": False})
    ).status_code == 200
    # Bob is disabled, so Alice is the last active admin.
    assert (
        await member.patch(f"/api/users/{admin_id}", json={"is_admin": False})
    ).status_code == 401
    assert (
        await admin.patch(f"/api/users/{admin_id}", json={"is_admin": False})
    ).status_code == 409
