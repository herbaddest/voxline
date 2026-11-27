#!/usr/bin/env bash
# Daily database backup, keeps 14 days.  Cron:  15 3 * * * /srv/voxline/deploy/backup.sh
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p /srv/backups
f="/srv/backups/voxline-$(date +%F-%H%M).sql.gz"
docker compose exec -T db pg_dump -U voxline -d voxline | gzip > "$f"
find /srv/backups -name 'voxline-*.sql.gz' -mtime +14 -delete
echo "Saved $f"
