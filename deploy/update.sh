#!/usr/bin/env bash
# Pull the latest code and redeploy. Migrations run automatically when the API starts.
set -euo pipefail
cd "$(dirname "$0")"
./backup.sh
git -C .. pull --ff-only
docker compose up -d --build
docker compose exec backend python -m scripts.seed
docker image prune -f
docker compose ps
