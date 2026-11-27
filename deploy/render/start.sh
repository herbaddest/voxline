#!/usr/bin/env bash
# Starts Voxline in one container: migrations + first-start setup, then the API and the website.
# If either process exits, the container exits and Render restarts it.
set -euo pipefail
APP_DIR="${APP_DIR:-/app}"
PORT="${PORT:-10000}"

export ENVIRONMENT="${ENVIRONMENT:-production}"
export COOKIE_SECURE="${COOKIE_SECURE:-true}"
# Render provides the public address (https://<name>.onrender.com) in RENDER_EXTERNAL_URL.
SITE_URL="${FRONTEND_URL:-${RENDER_EXTERNAL_URL:-http://localhost:$PORT}}"
export FRONTEND_URL="${SITE_URL%/}"
export CORS_ORIGINS="${CORS_ORIGINS:-$FRONTEND_URL}"

: "${SECRET_KEY:?Set SECRET_KEY (render.yaml generates one)}"
: "${DATABASE_URL:?Set DATABASE_URL to the Supabase session pooler connection string}"
if [ -z "${CREDENTIALS_ENCRYPTION_KEY:-}" ]; then
  # Derived from SECRET_KEY so it stays the same across restarts. Changing SECRET_KEY then makes stored
  # proxy/RDP logins unreadable, so set CREDENTIALS_ENCRYPTION_KEY yourself if you ever plan to rotate it.
  CREDENTIALS_ENCRYPTION_KEY="$(python -c 'import base64,hashlib,os; print(base64.urlsafe_b64encode(hashlib.sha256(b"voxline-credentials:" + os.environ["SECRET_KEY"].encode()).digest()).decode())')"
  export CREDENTIALS_ENCRYPTION_KEY
fi

cd "$APP_DIR/backend"
alembic upgrade head
python -m scripts.prepare_deploy

uvicorn main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips='127.0.0.1' &
cd "$APP_DIR/frontend"
node node_modules/next/dist/bin/next start -H 0.0.0.0 -p "$PORT" &

wait -n
echo "A Voxline process exited; stopping the container so it restarts." >&2
exit 1
