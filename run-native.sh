#!/bin/bash
set -euo pipefail

root="$(cd "$(dirname "$0")" && pwd)"
state="$root/data/native"
label=local.shtab.native
domain="gui/$(id -u)"
job="$domain/$label"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

serve() {
    local port="$1"
    local brew_prefix pg_bin redis_bin pg_pid redis_pid api_pid web_pid attempt
    brew_prefix="$(brew --prefix)"
    pg_bin="$brew_prefix/opt/postgresql@16/bin"
    redis_bin="$brew_prefix/opt/redis/bin"
    pg_pid= redis_pid= api_pid= web_pid=

    shutdown() {
        trap - EXIT INT TERM
        local pid
        for pid in "$web_pid" "$api_pid" "$redis_pid"; do
            if [[ -n "$pid" ]]; then kill -TERM "$pid" 2>/dev/null || true; fi
        done
        if [[ -n "$pg_pid" ]]; then kill -INT "$pg_pid" 2>/dev/null || true; fi
        wait || true
    }

    trap shutdown EXIT
    trap 'exit 0' INT TERM
    set -a
    . "$state/.env"
    set +a
    export SHTAB_PUBLIC_URL="http://127.0.0.1:$port"
    export SHTAB_DEV_PLUGIN_SOURCES_DIR="$(dirname "$root")"
    export PYTHONPATH="$root/../todo/src:$root/../notes/src${PYTHONPATH:+:$PYTHONPATH}"
    export LC_ALL=en_US.UTF-8

    "$pg_bin/postgres" -D "$state/postgresql" -h 127.0.0.1 -p 15432 -k "$state/socket" &
    pg_pid=$!
    "$redis_bin/redis-server" "$state/redis.conf" &
    redis_pid=$!
    for ((attempt = 0; attempt < 30; attempt++)); do
        if "$pg_bin/pg_isready" -q -h "$state/socket" -p 15432 -d postgres; then break; fi
        kill -0 "$pg_pid" "$redis_pid" || exit 1
        sleep 1
    done
    "$pg_bin/pg_isready" -q -h "$state/socket" -p 15432 -d postgres
    cd "$root"
    .venv/bin/python -m uvicorn shtab_core.main:app --host 127.0.0.1 --port 8000 \
        --reload --reload-dir core/src --reload-dir ../todo/src --reload-dir ../notes/src &
    api_pid=$!
    cd "$root/web"
    ./node_modules/.bin/vite --host 127.0.0.1 --port "$port" &
    web_pid=$!

    while kill -0 "$pg_pid" "$redis_pid" "$api_pid" "$web_pid" 2>/dev/null; do sleep 1; done
    echo "A Shtab process stopped. See $state/service.log." >&2
    exit 1
}

case "${1:-start}" in
    start)
        port="${2:-3080}"
        if launchctl print "$job" >/dev/null 2>&1; then
            echo "Shtab is already loaded. Use $0 status or $0 stop."
            exit 0
        fi
        test -f "$state/.env" && test -f "$state/postgresql/PG_VERSION" || {
            echo "Native Shtab data are missing from $state." >&2
            exit 1
        }
        for listen_port in "$port" 8000 15432 16379; do
            if nc -z -w 1 127.0.0.1 "$listen_port"; then
                echo "Port $listen_port is already in use." >&2
                exit 1
            fi
        done
        umask 077
        "$root/.venv/bin/python" - "$root" "$state" "$label" "$port" <<'PY'
import plistlib
import sys
from pathlib import Path

root, state, label, port = sys.argv[1:]
log = f"{state}/service.log"
job = {
    "Label": label,
    "ProgramArguments": ["/bin/bash", f"{root}/run-native.sh", "serve", port],
    "RunAtLoad": True,
    "StandardOutPath": log,
    "StandardErrorPath": log,
}
Path(state, f"{label}.plist").write_bytes(plistlib.dumps(job))
PY
        launchctl bootstrap "$domain" "$state/$label.plist"
        for ((attempt = 0; attempt < 45; attempt++)); do
            if curl -fsS --max-time 1 "http://127.0.0.1:$port/api/health" >/dev/null 2>&1; then
                echo "Shtab is running at http://127.0.0.1:$port/"
                exit 0
            fi
            sleep 1
        done
        echo "Shtab did not become ready. See $state/service.log." >&2
        launchctl bootout "$job"
        exit 1
        ;;
    stop)
        if launchctl print "$job" >/dev/null 2>&1; then launchctl bootout "$job"; fi
        ;;
    status)
        launchctl print "$job"
        ;;
    serve)
        serve "$2"
        ;;
    *)
        echo "Usage: $0 [start [port] | stop | status]" >&2
        exit 2
        ;;
esac
