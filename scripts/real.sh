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

(cd "$ROOT/frontend" && npm ci --silent && npm run build)
cd "$ROOT/backend"
uv run --frozen alembic upgrade head
echo "Open http://127.0.0.1:8400"
exec uv run --frozen python -m app
