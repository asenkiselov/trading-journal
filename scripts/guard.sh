# Checks before code touches real data. Sourced, not run.
require_clean_main() {
  [ "$(git -C "$ROOT" branch --show-current)" = "main" ] ||
    { echo "The real copy runs only from the main branch." >&2; exit 1; }
  [ -z "$(git -C "$ROOT" status --porcelain)" ] ||
    { echo "There are uncommitted changes; the real copy will not run." >&2; exit 1; }
}
require_finished_restore() {
  [ ! -e "$DATA_DIR/.restore-incomplete" ] ||
    { echo "A restore was not finished. Run scripts/backup.sh real restore <file> again." >&2; exit 1; }
}
