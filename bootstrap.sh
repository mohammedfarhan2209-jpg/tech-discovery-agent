#!/bin/sh
# First initialization only. Never replace an existing admin secret.
set -eu
umask 077
mkdir -p secrets
for name in db_password app_password; do
  test -e secrets/$name || openssl rand -hex 32 > secrets/$name
done
docker compose run --rm --no-deps -T -v tech-discovery-agent_dbkeys:/keys --entrypoint sh database -ec '
  test ! -e /keys/db_password
  umask 077
  cat > /keys/db_password
  chown postgres:postgres /keys/db_password
' < secrets/db_password
docker compose up -d --wait database
docker compose exec -T database psql -X -v ON_ERROR_STOP=1 -U postgres -d discovery < migrations/001.sql
# psql hashes the password before sending it to PostgreSQL.
cat secrets/app_password secrets/app_password | docker compose exec -T database psql -X -v ON_ERROR_STOP=1 -U postgres -d discovery -c '\password discovery_app'
