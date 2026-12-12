"""Core tests on real PostgreSQL (shtab_test database) and Redis (db 15).

The base stack must be running: docker compose up -d (in infra/).
The DB password comes from infra/.env; SHTAB_TEST_DATABASE_URL overrides the URL.
"""

import os
import subprocess
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

CORE = Path(__file__).resolve().parents[1]
INFRA_ENV = CORE.parent / "infra" / ".env"


def _infra_env(key: str) -> str:
    for line in INFRA_ENV.read_text("utf-8").splitlines():
        name, sep, value = line.partition("=")
        if sep and name == key:
            return value
    raise RuntimeError(f"{key} is missing from {INFRA_ENV}")


os.environ["SHTAB_DATABASE_URL"] = os.environ.get("SHTAB_TEST_DATABASE_URL") or (
    f"postgresql+asyncpg://shtab:{_infra_env('SHTAB_DB_PASS')}@localhost:5432/shtab_test"
)
os.environ["SHTAB_REDIS_URL"] = (
    os.environ.get("SHTAB_TEST_REDIS_URL")
    or f"redis://:{_infra_env('REDIS_PASS')}@localhost:6379/15"
)
os.environ["SHTAB_SECRET_KEY"] = "test-secret-test-secret-test-secret-0123"
os.environ["SHTAB_PUBLIC_URL"] = "http://shtab.localhost"

if urlsplit(os.environ["SHTAB_DATABASE_URL"]).path != "/shtab_test":
    raise RuntimeError("Integration tests require a dedicated shtab_test database")
if urlsplit(os.environ["SHTAB_REDIS_URL"]).path != "/15":
    raise RuntimeError("Integration tests require a dedicated Redis database 15")

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from shtab_core.constants import (  # noqa: E402
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    REFRESH_COOKIE_PATH,
)
from shtab_core.db import engine, get_session_factory  # noqa: E402
from shtab_core.main import app  # noqa: E402
from shtab_core.sessions import redis  # noqa: E402
from shtab_core.tokens import issue_pair  # noqa: E402
from shtab_core.uow import UnitOfWork  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    """Run migrations down and up, which also checks they are reversible."""
    for command, target in (("downgrade", "base"), ("upgrade", "head")):
        subprocess.run(
            [sys.executable, "-m", "alembic", command, target],
            cwd=CORE,
            env=os.environ,
            check=True,
            capture_output=True,
        )


@pytest.fixture(autouse=True)
async def clean_state(migrated_db):
    async with engine.begin() as conn:
        await conn.execute(
            text("TRUNCATE plugins, users_projects, projects, users, organization")
        )

    await redis.flushdb()
    yield


@pytest.fixture
def new_client():
    """Client factory: each client is a separate browser with its own cookies."""

    @asynccontextmanager
    async def factory() -> AsyncIterator[AsyncClient]:
        transport = ASGITransport(app=app)

        async with AsyncClient(
            transport=transport, base_url="http://shtab.localhost"
        ) as client:
            yield client

    return factory


@pytest.fixture
def login():
    """Stands in for login: creates the user and sets a session cookie."""

    async def do_login(client: AsyncClient, username: str, name: str | None = None):
        async with UnitOfWork(get_session_factory()) as uow, uow.transaction():
            user = await uow.users.create(
                username, name or username.title(), f"{username}@example.test"
            )
            await uow.users.mark_login(user, datetime.now(UTC))

        tokens = issue_pair(user.id)
        client.cookies.set(ACCESS_COOKIE, tokens.access_token)
        client.cookies.set(
            REFRESH_COOKIE, tokens.refresh_token, path=REFRESH_COOKIE_PATH
        )
        return user

    return do_login
