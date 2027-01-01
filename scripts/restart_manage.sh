#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if command -v systemctl >/dev/null 2>&1 && systemctl cat movarex-manage.service >/dev/null 2>&1; then
  systemctl restart movarex-manage
  exit 0
fi

PORT="${MANAGE_PORT:-8081}"
PIDFILE="$ROOT/data/manage.pid"
LOGFILE="$ROOT/data/manage.log"
mkdir -p "$ROOT/data"

if [[ -f "$PIDFILE" ]]; then
  old_pid="$(cat "$PIDFILE" || true)"
  if [[ -n "${old_pid}" ]] && kill -0 "$old_pid" 2>/dev/null; then
    kill "$old_pid" || true
    sleep 1
  fi
fi

if command -v fuser >/dev/null 2>&1; then
  fuser -k "${PORT}/tcp" >/dev/null 2>&1 || true
  sleep 1
fi

nohup "$ROOT/.venv/bin/uvicorn" app.manage:app --host 127.0.0.1 --port "$PORT" >"$LOGFILE" 2>&1 &
echo $! >"$PIDFILE"
