# Shtab

Коротко: [контракт плагина](PLUGIN_CONTRACT.md) · [ближайшие задачи](TODO.md).

Своя рабочая экосистема организации на своём сервере. **Ядро** хранит организацию,
аккаунты, проекты и маркет плагинов. Всё остальное — **плагины**, которые ставятся
из маркета: задачи, заметки, позже мессенджер, мониторинг и интеграции.
ИИ-помощник (ChatGPT / Claude) работает с системой через MCP.

Подробно об архитектуре и принятых решениях — в [docs/PLAN.md](docs/PLAN.md).

```
              Браузер / телефон / ChatGPT / Claude
                              │
                          Nginx
                              │
 ┌─────────────────────────── ЯДРО ───────────────────────────┐
 │ Организация · Пользователи и роли · Проекты · Маркет · MCP │
 └────────┬────────────────────────────────────────▲──────────┘
  вебхуки │                                REST API │
          ▼                                         │
     📋 Задачи        📝 Заметки        … другие плагины (у каждого своя БД)
```

## Состояние

| Шаг | Что | |
|---|---|---|
| 1 | Локальный фундамент: Nginx, PostgreSQL, Redis | ✅ |
| 2 | Ядро: мастер первого запуска, пользователи и роли | ✅ |
| 3 | Веб-интерфейс ядра, каталог GitHub-плагинов и MCP-шлюз | ✅ |
| 4 | Вход по паролю вместо Authentik: JWT, приглашения, отзыв токенов | ✅ бэкенд, ⏳ форма во фронте |

## Структура

```
infra/            Docker Compose, генератор секретов
core/             ядро: FastAPI, SQLAlchemy, Alembic
core/plugins/     установленные плагины (участники workspace)
web/              фронт ядра (React)
```

Python-сервисы — один uv-workspace с общим `uv.lock` (корневой `pyproject.toml`).
Плагины устанавливаются из каталога Shtab. Исходники находятся в отдельных репозиториях организации [shtab-project](https://github.com/shtab-project).

## Запуск локально

### Native development on macOS

After restoring the local PostgreSQL and Redis data, start Shtab from this repository:

```bash
./run-native.sh start
```

Open [Shtab](http://127.0.0.1:3080/). Use `./run-native.sh stop` to stop it
or `./run-native.sh status` to inspect the launchd job. The launcher expects
Homebrew PostgreSQL 16, Redis, the Python environment in `.venv`, and the
frontend dependencies in `web/node_modules`.

The database, Redis state, local credentials, and logs live in `data/native/`.
The Vite server reloads core frontend changes. After changing Todo or Notes
frontend assets in the sibling repositories, refresh the plugin page.

### Docker

Для VPS по IP: [установщик и инструкция](docs/VPS-INSTALL.md).

Нужны Docker Desktop (WSL2) и [uv](https://docs.astral.sh/uv/).

Сгенерировать `infra/.env` со случайными секретами:

```bash
python infra/scripts/gen_env.py
```

Запустить сервисы из корня репозитория:

```bash
docker compose -f infra/docker-compose.yml up -d --build
```

Откройте [Shtab](http://localhost:3000). Первую ссылку для входа выдаёт скрипт (создаёт аккаунт, если его нет):

```bash
docker compose -f infra/docker-compose.yml exec core .venv/bin/python core/scripts/invite.py ИМЯ
```

Откройте ссылку, задайте пароль, затем создайте организацию. Форма входа во фронте пока заглушка: логин работает через API (`POST /api/auth/login`).

[Swagger](http://localhost:3000/api/docs) (только для администраторов).

## Тесты

```bash
uv run --package shtab-core pytest --confcutdir=core/tests/unit core/tests/unit
```
