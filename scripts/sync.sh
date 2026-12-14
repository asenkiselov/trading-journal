#!/bin/sh
# Set up the broker connection and sync by hand. The token stays in the Keychain.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)

usage() {
  echo "Usage: scripts/sync.sh dev|real setup|now|status|reprocess [--user <name>]" >&2
  exit 2
}
[ $# -ge 2 ] || usage
case "$1" in dev | real) COPY=$1 ;; *) usage ;; esac
case "$2" in setup | now | status | reprocess) ;; *) usage ;; esac
shift

if [ "$COPY" = real ]; then
  . "$ROOT/scripts/guard.sh"
  require_clean_main
fi
. "$ROOT/scripts/common.sh"
export ENV_NAME="$COPY" DB_NAME="journal_$COPY"
# only the real copy reads the token; the development copy uses a made-up broker
if [ "$COPY" = real ] && [ -n "${IBKR_KEYCHAIN_ACCOUNT:-}" ]; then
  export KEYCHAIN_ACCOUNT="$IBKR_KEYCHAIN_ACCOUNT"
fi
data_folder "$COPY"
if [ "$COPY" = real ]; then require_finished_restore; fi

cd "$ROOT/backend"
uv run --frozen alembic upgrade head
exec uv run --frozen python -m app.sync.command "$@"
