from shtab_core.constants import ACCESS_COOKIE, REFRESH_COOKIE


async def test_first_setup_makes_admin(new_client, login):
    async with new_client() as alice, new_client() as bob:
        assert (await alice.get("/api/setup")).json() == {
            "initialized": False,
            "organization": None,
        }
        assert (
            await alice.post("/api/setup", json={"organization_name": "X"})
        ).status_code == 401
        await login(alice, "alice")
        r = await alice.post(
            "/api/setup", json={"organization_name": "  Test organization "}
        )
        assert r.status_code == 201
        assert r.json()["name"] == "Test organization"
        me = (await alice.get("/api/me")).json()
        assert me["user"]["is_admin"] and me["user"]["is_trusted"]
        assert me["organization"]["name"] == "Test organization"
        assert (await alice.get("/api/setup")).json()["initialized"] is True
        # Nobody can set it up again, neither the same user nor another
        assert (
            await alice.post("/api/setup", json={"organization_name": "Y"})
        ).status_code == 409
        await login(bob, "bob")
        assert (
            await bob.post("/api/setup", json={"organization_name": "Z"})
        ).status_code == 409
        bob_me = (await bob.get("/api/me")).json()["user"]
        assert not bob_me["is_admin"] and not bob_me["is_trusted"]


async def test_logout_kills_session(new_client, login):
    async with new_client() as client:
        await login(client, "alice")
        stolen_cookie = client.cookies[ACCESS_COOKIE]
        assert (await client.post("/api/auth/logout")).status_code == 204
        assert (await client.get("/api/me")).status_code == 401
        # The old cookie stops working after logout (the session is gone from Redis)
        client.cookies.set(ACCESS_COOKIE, stolen_cookie)
        assert (await client.get("/api/me")).status_code == 401


async def test_unknown_session_is_rejected(new_client):
    async with new_client() as client:
        client.cookies.set(ACCESS_COOKIE, "forged")
        assert (await client.get("/api/me")).status_code == 401


async def test_admin_manages_roles(new_client, login):
    async with new_client() as alice, new_client() as bob:
        await login(alice, "alice")
        await alice.post("/api/setup", json={"organization_name": "Org"})
        await login(bob, "bob")
        assert (await bob.get("/api/users")).status_code == 403
        users = {u["username"]: u for u in (await alice.get("/api/users")).json()}
        assert set(users) == {"alice", "bob"}
        bob_id, alice_id = users["bob"]["id"], users["alice"]["id"]
        assert (
            await bob.patch(f"/api/users/{bob_id}", json={"is_admin": True})
        ).status_code == 403
        r = await alice.patch(f"/api/users/{bob_id}", json={"is_trusted": True})
        assert (
            r.status_code == 200 and r.json()["is_trusted"] and not r.json()["is_admin"]
        )
        # The last admin can't be demoted
        r = await alice.patch(f"/api/users/{alice_id}", json={"is_admin": False})
        assert r.status_code == 409
        await alice.patch(f"/api/users/{bob_id}", json={"is_admin": True})
        r = await alice.patch(f"/api/users/{alice_id}", json={"is_admin": False})
        assert r.status_code == 200 and not r.json()["is_admin"]
        assert (await alice.get("/api/users")).status_code == 403


async def test_invite_login_refresh_logout_on_real_redis(new_client, login):
    async with new_client() as admin, new_client() as guest:
        await login(admin, "root")
        await admin.post("/api/setup", json={"organization_name": "Org"})
        invite = (
            await admin.post("/api/users", json={"username": "Bob", "name": "Bob"})
        ).json()
        password = {"token": invite["token"], "password": "correct horse battery"}
        assert (
            await guest.post("/api/auth/password", json=password)
        ).status_code == 200
        assert (
            await guest.post("/api/auth/password", json=password)
        ).status_code == 400

        old_refresh = guest.cookies.get(REFRESH_COOKIE, path="/api/auth")
        assert (await guest.post("/api/auth/refresh")).status_code == 204
        assert (await guest.get("/api/me")).json()["user"]["username"] == "Bob"
        async with new_client() as thief:
            thief.cookies.set(REFRESH_COOKIE, old_refresh, path="/api/auth")
            assert (await thief.post("/api/auth/refresh")).status_code == 401

        access = guest.cookies[ACCESS_COOKIE]
        assert (await guest.post("/api/auth/logout")).status_code == 204
        guest.cookies.set(ACCESS_COOKIE, access)
        assert (await guest.get("/api/me")).status_code == 401
        assert (await guest.post("/api/auth/refresh")).status_code == 401

        login_body = {"username": "bob", "password": "correct horse battery"}
        assert (await guest.post("/api/auth/login", json=login_body)).status_code == 200
        await admin.patch(
            f"/api/users/{invite['user']['id']}", json={"is_active": False}
        )
        assert (await guest.get("/api/me")).status_code == 401
        assert (await guest.post("/api/auth/login", json=login_body)).status_code == 403


async def test_health_with_real_dependencies(new_client):
    async with new_client() as client:
        response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "postgresql": True, "redis": True}
