#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.local/runtime/bin:$PATH"
case "${1:-start}" in
  start)
    if [ ! -f .local/postgres/PG_VERSION ]; then
      mkdir -p .local
      chmod 700 .local
      initdb -D .local/postgres --auth-local=peer --auth-host=reject --encoding=UTF8 --locale=C
    fi
    mkdir -p .local/socket
    chmod 700 .local/socket
    pg_ctl -D .local/postgres -l .local/postgres.log -o "-k $PWD/.local/socket -h '' -p 55432" start
    ;;
  stop) pg_ctl -D .local/postgres stop ;;
  *) echo "Usage: $0 start|stop" >&2; exit 2 ;;
esac
