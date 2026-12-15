#!/bin/sh
# Creates Traccar's database and login inside the shared Postgres, or updates the login's password.
# Run by the traccar-db-init service in docker-compose.yml on every start; safe to repeat.
set -eu

: "${TRACCAR_DB_PASSWORD:?Set TRACCAR_DB_PASSWORD in .env}"

export PGHOST="${PGHOST:-db}" PGUSER="$POSTGRES_USER" PGPASSWORD="$POSTGRES_PASSWORD" PGDATABASE="$POSTGRES_DB"

# The password goes in as a psql variable (:'pw'), so quotes or symbols in it cannot break the SQL.
if [ "$(psql -tAc "SELECT 1 FROM pg_roles WHERE rolname = 'traccar'")" = "1" ]; then
  echo "ALTER ROLE traccar WITH LOGIN PASSWORD :'pw';" | psql -q -v ON_ERROR_STOP=1 -v pw="$TRACCAR_DB_PASSWORD"
  echo "Traccar login exists: password updated."
else
  echo "CREATE ROLE traccar WITH LOGIN PASSWORD :'pw';" | psql -q -v ON_ERROR_STOP=1 -v pw="$TRACCAR_DB_PASSWORD"
  echo "Traccar login created."
fi

if [ "$(psql -tAc "SELECT 1 FROM pg_database WHERE datname = 'traccar'")" = "1" ]; then
  echo "Traccar database exists."
else
  psql -q -v ON_ERROR_STOP=1 -c "CREATE DATABASE traccar OWNER traccar"
  echo "Traccar database created."
fi
