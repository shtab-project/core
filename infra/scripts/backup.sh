#!/usr/bin/env bash
# Run from a native core checkout or a Compose deployment directory.
set -euo pipefail
umask 077
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH" LC_ALL=C COPYFILE_DISABLE=1
mode="${1:?Use native or compose}"
root="$PWD"
case "$mode" in
  native)
    state="$root/data/native"
    test -f "$state/.env"
    base="$state/backups/daily"
    export PATH="$(brew --prefix postgresql@16)/bin:$PATH"
    ;;
  compose)
    base="${SHTAB_BACKUP_DIR:-/var/backups/shtab}"
    if [[ -f compose.yaml ]]; then
      compose=(docker compose -f compose.yaml)
      config=(compose.yaml .env)
      for name in nginx.conf tls init-db dist; do
        if [[ -e "$name" ]]; then config+=("$name"); fi
      done
    else
      compose=(docker compose --env-file infra/vps/.env -f infra/compose.vps.yml)
      config=(infra/compose.vps.yml infra/vps/.env infra/init-db)
    fi
    ;;
  *) echo "Use native or compose" >&2; exit 2 ;;
esac
mkdir -p "$base"
test -O "$base" && test ! -L "$base" || exit 1
chmod 700 "$base"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
work="$(mktemp -d "$base/.pending.XXXXXXXX")"
temp="$(mktemp -d /tmp/shtab-verify.XXXXXXXX)"
running=""
cleanup() {
  if [[ -n "$running" ]]; then pg_ctl -D "$running" -m fast -w stop >/dev/null || return 1; fi
  if [[ -d "$temp" ]]; then find "$temp" -depth -delete; fi
  if [[ -d "$work" ]]; then find "$work" -depth -delete; fi
}
trap cleanup EXIT
cat > "$temp/verify.sql" <<'SQL'
SELECT 'users', count(*) FROM users
UNION ALL SELECT 'plugins', count(*) FROM plugins
UNION ALL SELECT 'tasks', coalesce(sum(json_array_length(tasks::json)), 0) FROM todo_workspaces
UNION ALL SELECT 'images', count(*) FROM todo_task_images
UNION ALL SELECT 'notes', count(*) FROM notes_entries;
SQL

start_copy() {
  pg_ctl -D "$1" -l "$temp/server.log" -o "-h '' -p 25440 -k $temp -c shared_buffers=16MB" -w start >/dev/null
  running="$1"
}

if [[ "$mode" == native ]]; then
  cp "$state/.env" "$state/redis.conf" "$work/"
  if pg_isready -qh "$state/socket" -p 15432 -d shtab; then
    pg_dump -h "$state/socket" -p 15432 -Fc -d shtab > "$work/shtab.dump"
    # Read the password from the protected environment without passing it in argv.
    source "$state/.env"
    export REDISCLI_AUTH
    REDISCLI_AUTH="$(printf '%s' "$SHTAB_REDIS_URL" | .venv/bin/python -c 'import sys; from urllib.parse import unquote, urlsplit; print(unquote(urlsplit(sys.stdin.read()).password or ""))')"
    redis-cli -h 127.0.0.1 -p 16379 --rdb "$work/redis.rdb" >/dev/null
    redis-check-rdb "$work/redis.rdb" >/dev/null
  else
    # Only open an offline copy. Reject a concurrent startup or checkpoint.
    before="$(pg_controldata "$state/postgresql")"
    grep -Eq '^Database cluster state: +shut down$' <<<"$before"
    test -z "$(ls -A "$state/postgresql/pg_tblspc")"
    test ! -L "$state/postgresql/pg_wal"
    cp -R "$state/postgresql" "$temp/source"
    tar -czf "$work/redis.tar.gz" -C "$state" redis
    test "$before" = "$(pg_controldata "$state/postgresql")"
    test ! -e "$state/postgresql/postmaster.pid"
    start_copy "$temp/source"
    pg_dump -h "$temp" -p 25440 -Fc -d shtab > "$work/shtab.dump"
    pg_ctl -D "$running" -m fast -w stop >/dev/null
    running=""
    tar -tzf "$work/redis.tar.gz" >/dev/null
  fi
  tar --exclude=.git --exclude=__pycache__ --exclude=node_modules -czf "$work/plugins.tar.gz" -C core plugins
  initdb -D "$temp/restore" -A trust -E UTF8 --locale=C >/dev/null
  start_copy "$temp/restore"
  pg_restore -h "$temp" -p 25440 -d postgres --exit-on-error --no-owner --no-acl "$work/shtab.dump"
  psql -X -h "$temp" -p 25440 -d postgres -v ON_ERROR_STOP=1 -Atf "$temp/verify.sql" > "$work/restored.counts"
else
  exec 9>"$base/.lock"
  flock -n 9
  dc() { "${compose[@]}" "$@"; }
  dc exec -T postgresql sh -ec 'pg_dump -U "$POSTGRES_USER" -Fc -d shtab' > "$work/shtab.dump"
  dc exec -T redis sh -ec '
    snapshot=$(mktemp)
    trap "unlink $snapshot" EXIT
    export REDISCLI_AUTH="$REDIS_PASS"
    redis-cli --rdb "$snapshot" >/dev/null
    redis-check-rdb "$snapshot" >/dev/null
    cat "$snapshot"
  ' > "$work/redis.rdb"
  test -s "$work/redis.rdb"
  dc exec -T core tar --exclude=.git --exclude=__pycache__ -czf - -C /app/core plugins > "$work/plugins.tar.gz"
  tar -czf "$work/config.tar.gz" "${config[@]}"
  tar -tzf "$work/config.tar.gz" >/dev/null
  image="$(docker inspect --format '{{.Image}}' "$(dc ps -q postgresql)")"
  docker run --rm -i --network none --user postgres --entrypoint sh \
    -e "VERIFY_SQL=$(cat "$temp/verify.sql")" -e PGDATA=/tmp/restore \
    "$image" -ec '
      initdb -D "$PGDATA" -A trust -E UTF8 --locale=C >/dev/null
      pg_ctl -D "$PGDATA" -l /tmp/pg.log -o "-k /tmp -c listen_addresses= -c shared_buffers=16MB" -w start >/dev/null
      pg_restore -h /tmp -d postgres --exit-on-error --no-owner --no-acl
      psql -X -h /tmp -d postgres -v ON_ERROR_STOP=1 -Atc "$VERIFY_SQL"
    ' < "$work/shtab.dump" > "$work/restored.counts"
fi
tar -tzf "$work/plugins.tar.gz" > "$temp/files"
for plugin in todo notes; do grep -qx "plugins/$plugin/manifest.json" "$temp/files"; done
test "$(wc -l < "$work/restored.counts")" -eq 5
(
  cd "$work"
  if [[ "$mode" == native ]]; then
    shasum -a 256 .env * > SHA256SUMS
    shasum -a 256 -c SHA256SUMS >/dev/null
  else
    sha256sum * > SHA256SUMS
    sha256sum -c SHA256SUMS >/dev/null
  fi
)
target="$base/snapshot-$stamp"
test ! -e "$target"
mv "$work" "$target"
echo "Verified backup: $target"
# Only rotate snapshots created by this job after publishing a verified replacement.
for old in "$base"/snapshot-????????T??????Z; do
  [[ -f "$old/SHA256SUMS" && ! -L "$old" && "$old" != "$target" ]] || continue
  if [[ -n "$(find "$old" -maxdepth 0 -type d -mtime +13 -print)" ]]; then
    find "$old" -depth -delete
  fi
done
