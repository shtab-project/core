# Локальное окружение

Из корня репозитория сгенерируйте `infra/.env` и запустите Docker Compose.

```bash
python infra/scripts/gen_env.py
docker compose -f infra/docker-compose.yml up -d --build
```

[Shtab](http://localhost:3000). PostgreSQL, Redis и установленные плагины хранятся в томах Docker.

## Обновление локальной установки

Разместите репозитории рядом: `shtab/core`, `shtab/notes`, `shtab/todo`.
Плагины notes и todo должны быть уже установлены через интерфейс Shtab.
Сохраните локальные изменения коммитами и отправьте их в upstream-ветки.

```bash
cd /Users/admin/projects/shtab/core
./update-local.sh --check
./update-local.sh
```

Скрипт поддерживает `docker compose` и `docker-compose`. Проверяет все три
репозитория, выполняет `fetch` и `pull --ff-only`, собирает core/web и переносит
исходники notes/todo в Docker-том. Выполняет миграции ядра и плагинов,
обновляет сведения об установленных плагинах и проверяет API.
Изменения для других установленных плагинов он не переносит.

Во время переноса приложение останавливается. Перед изменением Docker-тома
создаются `infra/local-backups/update-*/shtab.sql.gz` и `plugins.tar`.
При ошибке скрипт останавливается; автоматический откат миграций не выполняется.
Файлы установленного плагина заменяются снимком коммита из локального репозитория;
редактируйте исходники в соседних репозиториях, а не внутри контейнера.
`--check` не обновляет репозитории и не меняет контейнеры.


## Обновление VPS

```bash
cd /root/shtab/core
./update-local.sh --vps --check
./update-local.sh --vps
```

Для VPS используется только `infra/compose.vps.yml` с `infra/vps/.env`, существующим
Compose-проектом и его томами. Если имеется только VPS `.env`, режим выбирается
автоматически; если есть оба `.env`, укажите `--vps` или `--local` явно.
Недостающие соседние репозитории notes/todo клонируются из `shtab-project`.
`--check` сообщает об отсутствующих копиях, но не создаёт их.

Установленные плагины находятся внутри core в `/app/core/plugins` (Docker-том),
а их регистрации и пользовательские данные — в PostgreSQL. Соседние репозитории
на хосте служат источником обновлений, это не отдельная установка плагинов.
Скрипт сохраняет архив всего тома и базу перед заменой notes/todo;
другие установленные плагины остаются на месте. Правки внутри Docker-тома нужно
предварительно перенести в исходные репозитории: обновление заменяет код notes/todo.

## Release operations

For an existing native Mac installation follow the [native guide](../README.md#native-development-on-macos).
For scheduled backups and isolated restore checks see [recovery](../docs/BACKUPS.md).
The Docker update script requires clean sibling checkouts tracking their upstream
branches. A custom Compose deployment with a bind-mounted application directory
needs its own release procedure. Preserve the active environment, plugins, Redis,
database and TLS configuration, and verify GET /api/health after switching code.
