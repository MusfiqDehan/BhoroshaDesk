#!/bin/sh
set -eu
# Synchronize bhorosha_app role password from APP_DB_PASSWORD on first Postgres init.
if [ -n "${APP_DB_PASSWORD:-}" ]; then
  ESCAPED_PW=$(printf "%s" "$APP_DB_PASSWORD" | sed "s/'/''/g")
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -c "ALTER ROLE bhorosha_app WITH PASSWORD '${ESCAPED_PW}';"
fi
