#!/usr/bin/env bash
# Starts the whole night desk on this computer. It needs Docker, about 6 GB of memory and nothing else.
#
#   bash deploy/start.sh        twelve homes, and an AI that repeats what it has said before
#   bash deploy/start.sh 120    120 copies of the street, for tests/night.py
#   MODEL=live MODEL_URL=http://192.168.0.10:8080 bash deploy/start.sh        with a real AI: any server that speaks OpenAI's chat format
set -euo pipefail
cd "$(dirname "$0")"
streets="${1:-1}"

bash certificates.sh
docker compose build --quiet desk
docker compose up --detach --wait redis milvus
docker compose run --rm worker python -m nightdesk.notes milvus "$streets"
docker compose up --detach --wait || {
  # Whoever hasn't started says why.
  broken=$(docker compose ps --all --format "{{.Service}} {{.State}} {{.Health}}" | grep -v -E " running (healthy)?$" | cut -d " " -f 1 | sort -u || true)
  docker compose logs --no-color --no-log-prefix --tail 40 $broken
  exit 1
}
docker compose ps --format "table {{.Service}}\t{{.Status}}"
echo "The night desk is open. n8n: http://127.0.0.1:5678, the stand-ins: http://127.0.0.1:8001"
