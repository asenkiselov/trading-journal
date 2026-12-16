#!/bin/sh
# Start the MCP connector for Claude Code or the desktop app (spec 7, D-027).
# The key stays in the Keychain: name its item, never the key. stdout carries only the protocol.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)

usage() {
  echo "Usage: scripts/connector.sh dev|real trading-journal-agent-<...> [--files-dir <folder>]" >&2
  exit 2
}
[ $# -ge 2 ] || usage
case "$1" in real) PORT=8400 ;; dev) PORT=8000 ;; *) usage ;; esac
case "$2" in trading-journal-agent-*) ITEM=$2 ;; *) usage ;; esac
shift 2

PATH="$HOME/.local/bin:$PATH"
cd "$ROOT/backend"
exec uv run --frozen --quiet python -m app.connector \
  --key-item "$ITEM" --url "http://127.0.0.1:$PORT" "$@"
