#!/bin/sh
# Encrypted backups. The passphrase stays in the Keychain, or is typed to restore.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)

usage() {
  echo "Usage: scripts/backup.sh dev|real setup|now|list|test|restore <file>" >&2
  exit 2
}
[ $# -ge 2 ] || usage
case "$1" in dev | real) COPY=$1 ;; *) usage ;; esac
case "$2" in setup | now | list | test | restore) ACTION=$2 ;; *) usage ;; esac
shift 2
FILE=${1:-}
# the program runs from the backend folder, so a file named from here must still be found
case "$FILE" in "" | /*) ;; *) FILE="$PWD/$FILE" ;; esac

if [ "$COPY" = real ]; then
  . "$ROOT/scripts/guard.sh"
  require_clean_main
fi
. "$ROOT/scripts/common.sh"
export ENV_NAME="$COPY" DB_NAME="journal_$COPY"
if [ "$COPY" = real ] && [ -n "${IBKR_KEYCHAIN_ACCOUNT:-}" ]; then
  export KEYCHAIN_ACCOUNT="$IBKR_KEYCHAIN_ACCOUNT"
fi
use_backups
data_folder "$COPY"

cd "$ROOT/backend"
# restoring must find the database empty, so only a backup brings it up to date first
if [ "$ACTION" = now ]; then
  uv run --frozen alembic upgrade head
fi
exec uv run --frozen python -m app.backup.command "$ACTION" ${FILE:+"$FILE"}
