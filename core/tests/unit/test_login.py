"""Accounts, invites and login by password."""

import uuid
from datetime import timedelta
from unittest.mock import AsyncMock

import jwt
import pytest
from fakes import SignIn, redis_stub
from httpx import ASGITransport, AsyncClient

from shtab_core.config import settings
from shtab_core.constants import ACCESS_COOKIE, REFRESH_COOKIE
from shtab_core.db import get_session_factory
from shtab_core.dependencies import get_plugin_loader
from shtab_core.exceptions import UnauthorizedError
from shtab_core.invites import InviteStore, get_invites
from shtab_core.login_throttle import LoginThrottle, get_login_throttle
from shtab_core.main import app
from shtab_core.mcp_auth import McpStorage, get_mcp_tokens
from shtab_core.passwords import hash_password, verify_password
from shtab_core.sessions import SessionStore, get_sessions
from shtab_core.tokens import create_token, issue_pair, verify_token

PASSWORD = "correct horse battery"


@pytest.fixture
async def env(session_factory):
    redis = redis_stub()
    sessions = SessionStore(redis)
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_sessions] = lambda: sessions
    app.dependency_overrides[get_invites] = lambda: InviteStore(redis, ttl=60)
    app.dependency_overrides[get_login_throttle] = lambda: LoginThrottle(redis)
    app.dependency_overrides[get_mcp_tokens] = lambda: McpStorage(redis)
    app.dependency_overrides[get_plugin_loader] = lambda: AsyncMock()
    transport = ASGITransport(app=app)

    async with (
        AsyncClient(transport=transport, base_url=settings.public_url) as admin,
        AsyncClient(transport=transport, base_url=settings.public_url) as guest,
    ):
        await SignIn(session_factory)(admin, "root")
        await admin.post("/api/setup", json={"organization_name": "Org"})
        yield admin, guest

    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)


async def create_account(admin, username="Bob", **extra):
    response = await admin.post(
        "/api/users", json={"username": username, "name": "Bob", **extra}
    )
    assert response.status_code == 201, response.text
    return response.json()


async def accept(guest, invite, password=PASSWORD):
    return await guest.post(
        "/api/auth/password", json={"token": invite["token"], "password": password}
    )


async def log_in(guest, username="bob", password=PASSWORD):
    return await guest.post(
        "/api/auth/login", json={"username": username, "password": password}
    )


async def test_invite_sets_password_and_logs_in(env):
    admin, guest = env
    invite = await create_account(admin)
    assert invite["url"] == f"{settings.public_url}/invite?token={invite['token']}"
    assert invite["user"]["username"] == "Bob" and not invite["user"]["is_admin"]
    assert (await log_in(guest)).status_code == 401  # no password yet

    response = await accept(guest, invite)
    assert response.status_code == 200 and "HttpOnly" in response.headers["set-cookie"]
    assert (await guest.get("/api/me")).json()["user"]["username"] == "Bob"
    assert "password" not in response.text

    await guest.post("/api/auth/logout")
    assert (await guest.get("/api/me")).status_code == 401
    # Usernames are case-insensitive, passwords are not.
    assert (await log_in(guest, "BOB")).status_code == 200
    assert (await log_in(guest, "bob", PASSWORD.upper())).status_code == 401


async def test_invite_works_once_and_a_new_one_replaces_it(env):
    admin, guest = env
    first = await create_account(admin)
    user_id = first["user"]["id"]
    second = (await admin.post(f"/api/users/{user_id}/invite")).json()
    assert (await accept(guest, first)).status_code == 400
    assert (await accept(guest, second)).status_code == 200
    assert (await accept(guest, second, "another password")).status_code == 400
    unknown = {"token": "forged"}
    assert (await accept(guest, unknown)).status_code == 400


async def test_reset_invite_changes_password_and_ends_old_sessions(env):
    admin, guest = env
    invite = await create_account(admin)
    await accept(guest, invite)
    async with AsyncClient(
        transport=guest._transport, base_url=settings.public_url
    ) as other:
        await log_in(other)
        assert (await other.get("/api/me")).status_code == 200
        reset = (await admin.post(f"/api/users/{invite['user']['id']}/invite")).json()
        await accept(guest, reset, "brand new password")
        assert (await other.get("/api/me")).status_code == 401
        assert (await log_in(other)).status_code == 401
        assert (await log_in(other, password="brand new password")).status_code == 200


async def test_wrong_and_unknown_users_get_the_same_answer(env):
    admin, guest = env
    await accept(guest, await create_account(admin))
    wrong = await log_in(guest, "bob", "not the password")
    unknown = await log_in(guest, "nobody", "not the password")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_five_failures_lock_the_username(env):
    admin, guest = env
    await accept(guest, await create_account(admin))
    for _ in range(5):
        assert (await log_in(guest, password="wrong password")).status_code == 401
    assert (await log_in(guest)).status_code == 429
    assert (await log_in(guest, "alice")).status_code == 401  # others are not locked


async def test_success_resets_the_failure_count(env):
    admin, guest = env
    await accept(guest, await create_account(admin))
    for _ in range(4):
        await log_in(guest, password="wrong password")
    assert (await log_in(guest)).status_code == 200
    for _ in range(4):
        assert (await log_in(guest, password="wrong password")).status_code == 401


async def test_disabled_account_cannot_log_in_or_accept_an_invite(env):
    admin, guest = env
    invite = await create_account(admin)
    await accept(guest, invite)
    await guest.post("/api/auth/logout")
    user_id = invite["user"]["id"]
    await admin.patch(f"/api/users/{user_id}", json={"is_active": False})
    assert (await log_in(guest)).status_code == 403
    assert (await log_in(guest, password="wrong password")).status_code == 401
    reset = (await admin.post(f"/api/users/{user_id}/invite")).json()
    assert (await accept(guest, reset)).status_code == 403


async def test_only_admins_create_accounts_and_invites(env):
    admin, guest = env
    invite = await create_account(admin)
    await accept(guest, invite)
    body = {"username": "eve", "name": "Eve"}
    assert (await guest.post("/api/users", json=body)).status_code == 403
    user_id = invite["user"]["id"]
    assert (await guest.post(f"/api/users/{user_id}/invite")).status_code == 403
    async with AsyncClient(
        transport=guest._transport, base_url=settings.public_url
    ) as anonymous:
        assert (await anonymous.post("/api/users", json=body)).status_code == 401


async def test_account_validation(env):
    admin, _ = env
    await create_account(admin, "Bob")
    taken = await admin.post("/api/users", json={"username": "bOB", "name": "Other"})
    assert taken.status_code == 409
    for username in ("a", "has space", "x" * 151, "semi;colon"):
        response = await admin.post(
            "/api/users", json={"username": username, "name": "X"}
        )
        assert response.status_code == 422, username
    missing = await admin.post(f"/api/users/{'0' * 8}-0000-0000-0000-{'0' * 12}/invite")
    assert missing.status_code == 404


async def test_short_password_is_rejected_and_keeps_the_invite(env):
    admin, guest = env
    invite = await create_account(admin)
    assert (await accept(guest, invite, "short")).status_code == 422
    assert (await accept(guest, invite)).status_code == 200


async def test_password_hashing():
    hashed = await hash_password(PASSWORD)
    assert hashed.startswith("$argon2id$") and PASSWORD not in hashed
    assert await verify_password(hashed, PASSWORD)
    assert not await verify_password(hashed, "other")
    assert not await verify_password("not a hash", PASSWORD)
    # No password set: even the internal dummy password must not match.
    assert not await verify_password(None, "shtab")


async def test_login_sets_both_token_cookies(env):
    admin, guest = env
    await accept(guest, await create_account(admin))
    await guest.post("/api/auth/logout")
    response = await log_in(guest)
    cookies = {c.split("=", 1)[0]: c for c in response.headers.get_list("set-cookie")}
    assert set(cookies) == {ACCESS_COOKIE, REFRESH_COOKIE}
    for cookie in cookies.values():
        assert "HttpOnly" in cookie and "samesite=lax" in cookie.lower()
    assert "Max-Age=900" in cookies[ACCESS_COOKIE]
    assert "Path=/;" in cookies[ACCESS_COOKIE] + ";"
    assert "Max-Age=604800" in cookies[REFRESH_COOKIE]
    assert "Path=/api/auth" in cookies[REFRESH_COOKIE]


async def test_refresh_gives_a_new_pair(env):
    admin, guest = env
    await accept(guest, await create_account(admin))
    old_access = guest.cookies[ACCESS_COOKIE]
    response = await guest.post("/api/auth/refresh")
    assert response.status_code == 204
    assert {c.split("=", 1)[0] for c in response.headers.get_list("set-cookie")} == {
        ACCESS_COOKIE,
        REFRESH_COOKIE,
    }
    assert guest.cookies[ACCESS_COOKIE] != old_access
    assert (await guest.get("/api/me")).status_code == 200


async def test_refresh_token_works_once(env):
    admin, guest = env
    await accept(guest, await create_account(admin))
    old = guest.cookies.get(REFRESH_COOKIE, path="/api/auth")
    assert (await guest.post("/api/auth/refresh")).status_code == 204
    async with AsyncClient(
        transport=guest._transport, base_url=settings.public_url
    ) as replay:
        replay.cookies.set(REFRESH_COOKIE, old, path="/api/auth")
        assert (await replay.post("/api/auth/refresh")).status_code == 401
    # The owner's new pair is not affected.
    assert (await guest.post("/api/auth/refresh")).status_code == 204


async def test_refresh_rejects_missing_and_wrong_kind_of_token(env):
    admin, guest = env
    await accept(guest, await create_account(admin))
    access = guest.cookies[ACCESS_COOKIE]
    async with AsyncClient(
        transport=guest._transport, base_url=settings.public_url
    ) as anonymous:
        assert (await anonymous.post("/api/auth/refresh")).status_code == 401
        anonymous.cookies.set(REFRESH_COOKIE, access, path="/api/auth")
        assert (await anonymous.post("/api/auth/refresh")).status_code == 401
        anonymous.cookies.set(ACCESS_COOKIE, "garbage")
        assert (await anonymous.get("/api/me")).status_code == 401


async def test_refresh_token_is_not_an_access_token(env):
    admin, guest = env
    await accept(guest, await create_account(admin))
    refresh = guest.cookies.get(REFRESH_COOKIE, path="/api/auth")
    guest.cookies.set(ACCESS_COOKIE, refresh)
    assert (await guest.get("/api/me")).status_code == 401


async def test_logout_cancels_stolen_access_and_refresh_tokens(env):
    admin, guest = env
    await accept(guest, await create_account(admin))
    access = guest.cookies[ACCESS_COOKIE]
    refresh = guest.cookies.get(REFRESH_COOKIE, path="/api/auth")
    assert (await guest.post("/api/auth/logout")).status_code == 204
    async with AsyncClient(
        transport=guest._transport, base_url=settings.public_url
    ) as thief:
        thief.cookies.set(ACCESS_COOKIE, access)
        thief.cookies.set(REFRESH_COOKIE, refresh, path="/api/auth")
        assert (await thief.get("/api/me")).status_code == 401
        assert (await thief.post("/api/auth/refresh")).status_code == 401


async def test_disabling_cancels_refresh_and_stays_cancelled_after_reactivation(env):
    admin, guest = env
    invite = await create_account(admin)
    await accept(guest, invite)
    user_id = invite["user"]["id"]
    await admin.patch(f"/api/users/{user_id}", json={"is_active": False})
    assert (await guest.post("/api/auth/refresh")).status_code == 401
    await admin.patch(f"/api/users/{user_id}", json={"is_active": True})
    assert (await guest.post("/api/auth/refresh")).status_code == 401
    assert (await guest.get("/api/me")).status_code == 401
    assert (await log_in(guest)).status_code == 200


async def test_token_checks():
    user_id = uuid.uuid4()
    expired = create_token(user_id, "access", timedelta(seconds=-5))
    with pytest.raises(UnauthorizedError, match="expired"):
        verify_token(expired, "access")
    pair = issue_pair(user_id)
    payload = verify_token(pair.access_token, "access")
    assert payload.user_id == user_id and payload.token_type == "access"
    assert verify_token(pair.refresh_token, "refresh").jti != payload.jti
    with pytest.raises(UnauthorizedError, match="Invalid"):
        verify_token(pair.access_token, "refresh")
    forged = jwt.encode(payload.claims(), "x" * 40, algorithm="HS256")
    for token in (forged, "garbage", pair.access_token[:-2] + "xx", ""):
        with pytest.raises(UnauthorizedError, match="Invalid"):
            verify_token(token, "access")
    no_type = jwt.encode(
        payload.claims() | {"token_type": "other"}, settings.secret_key, "HS256"
    )
    with pytest.raises(UnauthorizedError, match="Invalid"):
        verify_token(no_type, "access")


async def test_other_apps_cookies_with_common_names_do_not_log_us_out(env):
    """Cookies are shared per host, not per port: gonets-chat also sets these names."""
    admin, guest = env
    await accept(guest, await create_account(admin))
    foreign = jwt.encode(
        {"sub": str(uuid.uuid4()), "exp": 9999999999}, "x" * 40, algorithm="HS256"
    )
    guest.cookies.set("access_token", foreign)
    guest.cookies.set("refresh_token", foreign)
    guest.cookies.set("refresh_token", foreign, path="/api/auth")
    assert (await guest.get("/api/me")).status_code == 200
    assert (await guest.post("/api/auth/refresh")).status_code == 204
