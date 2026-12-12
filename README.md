# Shtab

Shtab is a self-hosted workspace for one organization. The core provides
accounts, invitations, roles, a plugin catalog, the React shell and the MCP
gateway. [Todo](https://github.com/shtab-project/todo) and
[Notes](https://github.com/shtab-project/notes) provide private and shared data.
Project membership has a storage model only. There is no project UI or API yet.

[Roadmap](docs/PLAN.md) · [Tasks](TODO.md) · [Plugin contract](PLUGIN_CONTRACT.md) ·
[Operations](infra/README.md) · [Recovery](docs/BACKUPS.md)

## Release 0.2.0

| Component | Version | Latest migration |
| --- | --- | --- |
| Core | 0.2.0 | 0005 |
| Todo | 0.4.0 | todo_0003 |
| Notes | 0.1.5 | notes_0002 |

Use the [catalog](core/src/shtab_core/plugin_catalog.json) for exact tags
and commits. Catalog installation checks the pinned commit and manifest.
Installed versions stay in place until explicitly updated. Only install
trusted plugins. They execute Python in the API process and JS on its origin.

## Local Docker

From the repository root with Docker Compose v2 and Python installed, run

```sh
python3 infra/scripts/gen_env.py
docker compose -f infra/docker-compose.yml up -d --build
docker compose -f infra/docker-compose.yml exec core .venv/bin/python core/scripts/invite.py USERNAME
```

Open the one-time link privately. Set a password and name the organization.
The first user to complete setup becomes an administrator. Open
[the workspace](http://localhost:3000) and install Tasks and Notes from
Plugins. Use the [VPS guide](docs/VPS-INSTALL.md) for a separate installation.

**Upgrading from Authentik** requires a verified backup and a unique username
per account ignoring case. Migration 0005 keeps accounts. Issue an invite for
each existing account without a password. Rolling back that migration removes
local password hashes. Test upgrades on a copy first.

## Native development on macOS

An existing native installation needs Homebrew PostgreSQL 16, Redis, a
configured cluster and credentials in `data/native/`, the workspace virtual
environment, and `web/node_modules`. Keep the three checkouts side by side.
Run `./run-native.sh start`, then open http://127.0.0.1:3080/.
Use `./run-native.sh status` and `./run-native.sh stop` to manage the job.
The launcher reads sibling Todo and Notes sources. The registry and installed
manifests in `core/plugins/` still control plugin startup. Refresh the browser
after editing plugin assets. Each deployment owns its own data.

## Diagnostics and tests

- GET `/api/health` checks PostgreSQL and Redis concurrently with a 1.5-second
  timeout per check. HTTP 200 means both succeeded. HTTP 503 reports the failed
  dependencies as false. It does not check every plugin or validate migrations.
- Admins can use `/api/docs` and `/api/openapi.json`. The login form, invites,
  refresh and logout are built in. MCP is available at `/mcp/`.
- In a clean checkout run the commands below. Each workflow runs on pushes
  and pull requests. The core workflow also tests pinned plugin installation.

```sh
uv sync --locked --package shtab-core
source .venv/bin/activate
python -m pytest -q --confcutdir=core/tests/unit core/tests/unit
python -m pytest -q infra/tests
ruff check core/src core/tests core/scripts core/migrations infra/scripts infra/tests
pyright --pythonpath "$(which python)" core/src
(cd web && npm ci && npm run build)
```

The integration suite resets a PostgreSQL database and flushes Redis DB 15.
Use disposable instances only. Set SHTAB_TEST_DATABASE_URL to an asyncpg URL
ending in /shtab_test and SHTAB_TEST_REDIS_URL to a Redis URL ending in /15.
Then run `python -m pytest -q core/tests/test_core.py` as a separate process.
See [CI](.github/workflows/ci.yml) for the full setup. Installed plugins extend
the uv workspace, so refresh the committed lockfile from a clean core checkout.
