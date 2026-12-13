#!/bin/sh
# Development copy: its own database and folder, never given the IBKR token.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
. "$ROOT/scripts/common.sh"

export ENV_NAME=dev DB_NAME=journal_dev PORT=8000
data_folder dev
# the screens' development server is a second address
export ALLOWED_ORIGINS=http://127.0.0.1:5173,http://localhost:5173

cd "$ROOT/backend"
uv run alembic upgrade head
uv run python -m app &
BACKEND=$!
trap 'kill "$BACKEND" 2>/dev/null || true' EXIT INT TERM

cd "$ROOT/frontend"
[ -d node_modules ] || npm ci
echo "Open http://127.0.0.1:5173"
npm run dev
