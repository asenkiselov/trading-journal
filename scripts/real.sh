#!/bin/sh
# Real copy: your own data. Starts only from a clean main branch.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)

. "$ROOT/scripts/guard.sh"
require_clean_main

. "$ROOT/scripts/common.sh"

export ENV_NAME=real DB_NAME=journal_real PORT=8400 STATIC_DIR="$ROOT/frontend/dist"
[ -n "${IBKR_KEYCHAIN_ACCOUNT:-}" ] && export KEYCHAIN_ACCOUNT="$IBKR_KEYCHAIN_ACCOUNT"
data_folder real
require_finished_restore
use_backups

(cd "$ROOT/frontend" && npm ci --silent && npm run build)
cd "$ROOT/backend"
uv run --frozen alembic upgrade head
# syncs with the broker at start, daily and on request
uv run --frozen python -m app.sync.worker &
WORKER=$!
trap 'kill "$WORKER" 2>/dev/null || true' EXIT INT TERM

echo "Open http://127.0.0.1:8400"
uv run --frozen python -m app
