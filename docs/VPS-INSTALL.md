# Установка на VPS по IP

Поддерживается Linux VPS с Ubuntu или Debian и публичным IPv4. Нужен доступ root/sudo.
Обычный файловый хостинг без Docker не подходит. Первый запуск скачивает образы и собирает приложение.
На новом сервере Docker устанавливается из официального подписанного apt-репозитория
([Ubuntu](https://docs.docker.com/engine/install/ubuntu/), [Debian](https://docs.docker.com/engine/install/debian/)).
Существующий Docker не заменяется; для него нужен плагин Compose v2.

## Первый запуск

Загрузите `shtab-vps-install.tar.gz` на VPS, затем:

```bash
sudo mkdir -p /opt/shtab
sudo tar -xzf shtab-vps-install.tar.gz -C /opt/shtab
cd /opt/shtab
sudo bash install.sh --host 203.0.113.10
```

Замените `203.0.113.10` публичным IP своего VPS. Если исходники уже загружены и распакованы,
выполните только последнюю команду из корня проекта.

Установщик создаёт отдельный проект Compose `shtab-vps`, генерирует секреты,
применяет миграции и ставит «Задачи» и «Заметки».
Версии плагинов и их коммиты закреплены в каталоге ядра.

Первая ссылка для входа (создаёт аккаунт, если его нет):

```bash
sudo docker compose --env-file infra/vps/.env -f infra/compose.vps.yml exec core .venv/bin/python core/scripts/invite.py ИМЯ
```

Open the one-time link privately, set a password and sign in at `/login`.

После входа задайте название организации. В настройках первого пользователя появятся права администратора.
Плагины уже установлены и появятся в меню после завершения настройки организации.

Эта установка новая: локальные аккаунты, задачи и заметки с компьютера не переносятся.
Для переноса существующей установки нужен отдельный перенос PostgreSQL и секретов.

## Порты и конфигурация

- `80/tcp` — сайт;
- PostgreSQL, Redis и API ядра не публикуют порты на хосте.

Разрешите входящий порт `80` в панели VPS. SSH оставьте доступным.
Если порт занят другим сайтом, выберите свободный:

```bash
sudo bash install.sh --host 203.0.113.10 --port 8080
```

Без домена используется HTTP: пароли и данные передаются без шифрования.
Перед регулярной работой подключите домен и HTTPS.

Секреты находятся в `infra/vps/.env`, права файла `600`. Не публикуйте его.
Существующий локальный `infra/.env` не используется и не меняется.
Повторный запуск с тем же IP и портом сохраняет пароли и тома Docker.
Смена IP/порта и обновление уже установленных плагинов не выполняются автоматически.

Подготовить только конфигурацию:

```bash
sudo bash install.sh --host 203.0.113.10 --configure-only
```

## Управление

Команды выполняются из `/opt/shtab`:

```bash
sudo docker compose --env-file infra/vps/.env -f infra/compose.vps.yml ps
sudo docker compose --env-file infra/vps/.env -f infra/compose.vps.yml logs --tail=100
sudo docker compose --env-file infra/vps/.env -f infra/compose.vps.yml restart core web
```

Остановка без удаления данных:

```bash
sudo docker compose --env-file infra/vps/.env -f infra/compose.vps.yml down
```

Не добавляйте `--volumes` / `-v` к `down`: это удалит базу и другие данные.
Для резервной копии сохраните дамп PostgreSQL и весь `infra/vps`.
Перед обновлениями делайте резервную копию. Текущий установщик предназначен для новой установки
и повторного запуска той же версии.

See [backup scheduling and recovery](BACKUPS.md) before upgrading.
