#!/bin/sh
set -eu

if [ -n "${APP_DB_PASSWORD:-}" ]; then
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v app_pw="$APP_DB_PASSWORD" \
    -c "ALTER ROLE bhorosha_app WITH PASSWORD :'app_pw';"
fi
