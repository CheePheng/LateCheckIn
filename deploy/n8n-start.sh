#!/bin/sh
# Gives a fresh n8n its three workflows and their logins, puts them online, and starts it.
set -e
cat > /tmp/logins.json <<LOGINS
[
  {"id": "hostaway", "name": "Hostaway calls us", "type": "httpBasicAuth", "data": {"user": "${HOSTAWAY_LOGIN:-hostaway}", "password": "${HOSTAWAY_PASSWORD:-standin-password}"}},
  {"id": "desk", "name": "The night desk", "type": "httpHeaderAuth", "data": {"name": "X-Desk-Key", "value": "${DESK_KEY:-only-for-tests}"}},
  {"id": "airtable", "name": "Airtable", "type": "airtableTokenApi", "data": {"accessToken": "${AIRTABLE_TOKEN:-standin-token}"}}
]
LOGINS
n8n import:credentials --input=/tmp/logins.json
rm /tmp/logins.json
n8n import:workflow --separate --input=/workflows
for workflow in guest-writes morning-list wake-somebody; do
  n8n publish:workflow --id="$workflow"
done
exec n8n start
