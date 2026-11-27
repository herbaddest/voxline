#!/usr/bin/env bash
# One-time setup for a fresh Ubuntu 24.04 / Debian 12 VPS. Run as root:  bash server-setup.sh
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

apt-get update
apt-get -y upgrade
apt-get -y install ca-certificates curl git ufw unattended-upgrades openssl

# Docker Engine + Compose plugin
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi
systemctl enable --now docker

# Firewall: only SSH. The website arrives through the Cloudflare Tunnel (outbound), so ports 80/443 stay closed.
ufw allow OpenSSH
ufw --force enable

# 2 GB swap so the Next.js build doesn't run out of memory on small servers
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# Automatic security updates
dpkg-reconfigure -f noninteractive unattended-upgrades

mkdir -p /srv /srv/backups
echo "Server ready. Next: git clone your repo into /srv/voxline"
