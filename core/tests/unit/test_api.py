from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fakes import SignIn, redis_stub
from httpx import ASGITransport, AsyncClient

from shtab_core.db import get_session_factory
from shtab_core.dependencies import get_plugin_loader
from shtab_core.main import app
from shtab_core.routers import plugin_ui
from shtab_core.sessions import SessionStore, get_sessions


def plugin_payload():
    return {
        "id": "tasks",
        "name": "Tasks",
        "version": "1.0.0",
        "url": "https://github.com/example/tasks",
        "backend_entrypoint": "shtab_tasks.plugin:register",
        "frontend": {
            "entry": "frontend/index.js",
            "pages": [{"path": "/tasks", "element": "shtab-tasks"}],
            "menu_items": [
                {"slot": "sidebar.main", "title": "Tasks", "path": "/tasks"}
            ],
            "widgets": [{"slot": "today", "element": "shtab-tasks-today"}],
        },
    }


@pytest.fixture
async def api(session_factory):
    sessions = SessionStore(redis_stub())

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_sessions] = lambda: sessions
    plugin_loader = AsyncMock(deactivate=Mock())
    app.dependency_overrides[get_plugin_loader] = lambda: plugin_loader
    transport = ASGITransport(app=app)

    async with AsyncClient(
        transport=transport, base_url="http://shtab.localhost"
    ) as client:
        yield client, SignIn(session_factory)

    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)


async def test_setup_roles_and_logout(api):
    client, sign_in = api
    assert (await client.get("/api/setup")).json() == {
        "initialized": False,
        "organization": None,
    }
    assert (await client.get("/api/me")).status_code == 401
    await sign_in(client)
    assert (await client.get("/api/users")).status_code == 403
    response = await client.post("/api/setup", json={"organization_name": "  Shtab  "})
    assert response.status_code == 201
    assert response.json()["name"] == "Shtab"
    assert (await client.get("/api/setup")).json()["initialized"] is True
    assert (
        await client.post("/api/setup", json={"organization_name": "Other"})
    ).status_code == 409
    me = (await client.get("/api/me")).json()
    user_id = me["user"]["id"]
    assert me["user"]["is_admin"] and me["user"]["is_trusted"]
    assert (await client.get("/api/users")).json()[0]["id"] == user_id
    assert (
        await client.patch(f"/api/users/{user_id}", json={"is_admin": False})
    ).status_code == 409
    response = await client.patch(f"/api/users/{user_id}", json={"is_trusted": False})
    assert response.status_code == 200 and not response.json()["is_trusted"]

    assert (await client.post("/api/auth/logout")).status_code == 204
    assert (await client.get("/api/me")).status_code == 401


def test_openapi_dependency_graph():
    schema = app.openapi()
    assert "/api/setup" in schema["paths"]
    # Internal Depends parameters must not become query parameters.
    assert "parameters" not in schema["paths"]["/api/users"]["get"]


@pytest.mark.parametrize("signed_in,expected_status", [(False, 401), (True, 403)])
@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/plugins"),
        ("GET", "/api/plugins/tasks"),
        ("POST", "/api/plugins"),
        ("DELETE", "/api/plugins/tasks"),
    ],
)
async def test_plugin_routes_require_admin(
    api, signed_in, expected_status, method, path
):
    client, sign_in = api
    if signed_in:
        await sign_in(client)
    response = await client.request(
        method,
        path,
        json=plugin_payload() if method == "POST" else None,
        # Client-sent flags don't override the role from the DB.
        headers={"X-Is-Admin": "true"},
        params={"is_admin": "true"},
    )
    assert response.status_code == expected_status


async def test_admin_plugin_lifecycle_and_user_cannot_delete(api):
    client, sign_in = api
    await sign_in(client)
    await client.post("/api/setup", json={"organization_name": "Org"})
    assert (await client.get("/api/plugins")).json() == []

    response = await client.post("/api/plugins", json=plugin_payload())
    assert response.status_code == 201, response.text
    plugin = response.json()
    assert plugin["frontend"]["pages"] == plugin_payload()["frontend"]["pages"]
    assert (await client.get("/api/plugins/tasks")).json() == plugin
    assert (await client.get("/api/plugins")).json() == [plugin]
    assert (await client.post("/api/plugins", json=plugin_payload())).status_code == 409
    assert (await client.get("/api/plugins/missing")).status_code == 404
    assert (await client.delete("/api/plugins/missing")).status_code == 404

    await sign_in(client, "bob")
    assert (await client.delete("/api/plugins/tasks")).status_code == 403

    await sign_in(client, "alice")
    assert (await client.get("/api/plugins/tasks")).status_code == 200
    response = await client.delete("/api/plugins/tasks")
    assert response.status_code == 204
    assert response.content == b""
    assert (await client.get("/api/plugins")).json() == []


async def test_catalog_install_errors_preserve_status_and_detail(api):
    client, sign_in = api
    await sign_in(client)
    await client.post("/api/setup", json={"organization_name": "Org"})
    path = "/api/plugins/catalog"

    missing = await client.post(f"{path}/missing/install")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Plugin not found in the catalog"}

    loader = app.dependency_overrides[get_plugin_loader]()
    loader.install.side_effect = OSError("Installation failed")
    failed = await client.post(f"{path}/todo/install")
    assert failed.status_code == 502
    assert failed.json() == {"detail": "Failed to install the plugin. Try again."}


@pytest.mark.parametrize(
    "changes",
    [
        {"id": " "},
        {"version": ""},
        {"name": "x" * 201},
        {"is_admin": True},
        {"frontend": {"entry": "frontend/index.js", "pages": [{"path": "/tasks"}]}},
    ],
)
async def test_plugin_registration_validates_manifest(api, changes):
    client, sign_in = api
    await sign_in(client)
    await client.post("/api/setup", json={"organization_name": "Org"})
    payload = plugin_payload() | changes
    response = await client.post("/api/plugins", json=payload)
    assert response.status_code == 422
    assert (await client.get("/api/plugins")).json() == []


def test_plugin_routes_openapi():
    paths = app.openapi()["paths"]
    assert "post" in paths["/api/plugins"]
    assert "delete" in paths["/api/plugins/{plugin_id}"]
    assert "parameters" not in paths["/api/plugins"]["post"]
    assert paths["/api/plugins"]["post"]["requestBody"]["required"]


async def test_plugin_ui_for_regular_user_and_private_assets(
    api, tmp_path, monkeypatch
):
    monkeypatch.setattr(plugin_ui, "paths", SimpleNamespace(plugins=tmp_path))
    frontend = tmp_path / "tasks" / "frontend"
    frontend.mkdir(parents=True)
    source = "import './chunk.js'; export const ready = true;"
    (frontend / "index.js").write_text(source)
    (frontend / "chunk.js").write_text("export const ready = true;")
    (tmp_path / "tasks" / "secret.json").write_text('{"secret": true}')
    client, sign_in = api
    assert (await client.get("/api/plugin-ui")).status_code == 401
    assert (
        await client.get("/api/plugin-assets/tasks/frontend/index.js")
    ).status_code == 401
    await sign_in(client)
    await client.post("/api/setup", json={"organization_name": "Org"})
    assert (await client.post("/api/plugins", json=plugin_payload())).status_code == 201
    await sign_in(client, "bob")
    assert (await client.get("/api/plugins")).status_code == 403
    response = await client.get("/api/plugin-ui")
    assert response.status_code == 200, response.text
    plugin = response.json()[0]
    assert set(plugin) == {"id", "name", "version", "frontend"}
    entry = plugin["frontend"]["entry"]
    assert entry == "/api/plugin-assets/tasks/frontend/index.js"
    assert plugin["frontend"]["widgets"] == [
        {"slot": "today", "element": "shtab-tasks-today", "order": 100}
    ]
    response = await client.get(entry)
    assert response.status_code == 200 and response.text == source
    assert "javascript" in response.headers["content-type"]
    assert (
        await client.get("/api/plugin-assets/tasks/frontend/chunk.js")
    ).status_code == 200
    for path in ["secret.json", "frontend/%2e%2e%2fsecret.json", "frontend/missing.js"]:
        assert (await client.get(f"/api/plugin-assets/tasks/{path}")).status_code == 404
