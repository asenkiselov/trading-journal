#!/bin/sh
# Real copy: your own data. Starts only from a clean main branch.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)

[ "$(git -C "$ROOT" branch --show-current)" = "main" ] ||
  { echo "The real copy starts only from the main branch." >&2; exit 1; }
[ -z "$(git -C "$ROOT" status --porcelain)" ] ||
  { echo "There are uncommitted changes; the real copy will not start." >&2; exit 1; }

. "$ROOT/scripts/common.sh"

export ENV_NAME=real DB_NAME=journal_real PORT=8400 STATIC_DIR="$ROOT/frontend/dist"
[ -n "${IBKR_KEYCHAIN_ACCOUNT:-}" ] && export KEYCHAIN_ACCOUNT="$IBKR_KEYCHAIN_ACCOUNT"
data_folder real

(cd "$ROOT/frontend" && npm ci --silent && npm run build)
cd "$ROOT/backend"
uv run --frozen alembic upgrade head
echo "Open http://127.0.0.1:8400"
exec uv run --frozen python -m app
