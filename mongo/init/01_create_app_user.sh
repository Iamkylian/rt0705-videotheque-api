#!/bin/bash
# Runs once on first MongoDB container initialization.
set -euo pipefail

mongosh --quiet \
  -u "${MONGO_INITDB_ROOT_USERNAME}" \
  -p "${MONGO_INITDB_ROOT_PASSWORD}" \
  --authenticationDatabase admin <<EOF
use ${MONGO_DB_NAME}
db.createUser({
  user: "${MONGO_APP_USERNAME}",
  pwd: "${MONGO_APP_PASSWORD}",
  roles: [ { role: "readWrite", db: "${MONGO_DB_NAME}" } ]
})
EOF
