#!/bin/sh
# Gives a fresh n8n its three workflows and their logins, and puts them online. Then it starts n8n. After a restart, only n8n starts.
set -e
if [ ! -f ~/.n8n/has-workflows ]; then
  cat > /tmp/logins.json <<LOGINS
[
  {"id": "hostaway", "name": "Hostaway calls us", "type": "httpBasicAuth", "data": {"user": "${HOSTAWAY_LOGIN:-hostaway}", "password": "${HOSTAWAY_PASSWORD:-standin-password}"}},
  {"id": "desk", "name": "The night desk", "type": "httpHeaderAuth", "data": {"name": "X-Desk-Key", "value": "${DESK_KEY:-only-for-tests}"}},
  {"id": "airtable", "name": "Airtable", "type": "airtableTokenApi", "data": {"accessToken": "${AIRTABLE_TOKEN:-standin-token}"}}
]
LOGINS
  # n8n makes the newer kind of key when it starts for the first time. Until then, it can only lock the logins with the older kind.
  N8N_ENV_FEAT_ENCRYPTION_KEY_ROTATION=false n8n import:credentials --input=/tmp/logins.json
  rm /tmp/logins.json
  n8n import:workflow --separate --input=/workflows
  for workflow in guest-writes morning-list wake-somebody; do
    n8n publish:workflow --id="$workflow"
  done
  : > ~/.n8n/has-workflows
fi
exec n8n start
