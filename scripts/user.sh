#!/bin/sh
# Create the sign-in account, or reset its password.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)

usage() {
  echo "Usage: scripts/user.sh dev|real create|reset <username>" >&2
  exit 2
}
[ $# -eq 3 ] || usage
case "$1" in dev | real) COPY=$1 ;; *) usage ;; esac
shift

if [ "$COPY" = real ]; then
  . "$ROOT/scripts/guard.sh"
  require_clean_main
fi
. "$ROOT/scripts/common.sh"
export ENV_NAME="$COPY" DB_NAME="journal_$COPY"
data_folder "$COPY"
if [ "$COPY" = real ]; then require_finished_restore; fi

cd "$ROOT/backend"
uv run --frozen alembic upgrade head
exec uv run --frozen python -m app.users "$@"
