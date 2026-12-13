# Shared start-up for the development and real copies. Sourced, not run.
PATH="$HOME/.local/opt/node24/bin:$HOME/.local/bin:$PATH"

[ -f "$ROOT/.env" ] || { echo "Create .env from .env.example first." >&2; exit 1; }
set -a; . "$ROOT/.env"; set +a
# nothing from the shell or .env may change where the app listens or which database it uses
unset HOST ALLOWED_HOSTS DB_HOST DB_PORT DB_NAME DB_USER DB_PASSWORD_FILE STATIC_DIR ENV_NAME
export HOST=127.0.0.1
export DB_PASSWORD="$POSTGRES_PASSWORD"
# each copy sets its own token source; never inherit one
unset KEYCHAIN_ACCOUNT SECRETS_DIR

command -v colima >/dev/null && { colima status >/dev/null 2>&1 || colima start; }
docker-compose --project-directory "$ROOT" up -d --wait

for name in journal_test journal_real; do
  docker-compose --project-directory "$ROOT" exec -T db psql -U journal -d journal_dev -tAc \
    "select 1 from pg_database where datname='$name'" | grep -q 1 ||
    docker-compose --project-directory "$ROOT" exec -T db psql -U journal -d journal_dev -qc \
      "create database $name"
done

data_folder() {
  DATA_DIR="$HOME/Library/Application Support/trading-journal/$1"
  (umask 077; mkdir -p "$DATA_DIR")
  export DATA_DIR
}
