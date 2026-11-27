#!/usr/bin/env bash
# Creates deploy/.env with fresh secrets for your domain.   Usage: ./init-env.sh yourdomain.com
set -euo pipefail
cd "$(dirname "$0")"
DOMAIN="${1:?usage: ./init-env.sh yourdomain.com}"
DOMAIN="${DOMAIN#https://}"; DOMAIN="${DOMAIN#http://}"; DOMAIN="${DOMAIN%/}"
if [ -f .env ]; then echo "deploy/.env already exists; not overwriting it." >&2; exit 1; fi
fernet=$(openssl rand -base64 32 | tr '+/' '-_')
sed -e "s#^FRONTEND_URL=.*#FRONTEND_URL=https://${DOMAIN}#" \
    -e "s#^CORS_ORIGINS=.*#CORS_ORIGINS=https://${DOMAIN},https://www.${DOMAIN}#" \
    -e "s#^POSTGRES_PASSWORD=.*#POSTGRES_PASSWORD=$(openssl rand -hex 24)#" \
    -e "s#^SECRET_KEY=.*#SECRET_KEY=$(openssl rand -hex 48)#" \
    -e "s#^CREDENTIALS_ENCRYPTION_KEY=.*#CREDENTIALS_ENCRYPTION_KEY=${fernet}#" \
    .env.example > .env
chmod 600 .env
echo "Created deploy/.env for https://${DOMAIN}"
echo "Now paste TUNNEL_TOKEN (and Paystack keys when ready):  nano deploy/.env"
echo "Back up CREDENTIALS_ENCRYPTION_KEY somewhere safe (password manager)."
