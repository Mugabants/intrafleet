#!/bin/bash
# First-boot setup for an Ubuntu server on AWS (Lightsail "launch script" or EC2 "user data").
# Installs Docker, adds swap so the website build fits in 2 GB of RAM, and puts the code in /opt/intrafleet.
# It does not start the app: that needs the .env file first (docs/DEPLOY-AWS.md, step 4).
set -eux

REPO=https://github.com/Mugabants/intrafleet.git

# Docker Engine + Compose plugin
curl -fsSL https://get.docker.com | sh
usermod -aG docker ubuntu || true

# 2 GB swap: Traccar, Postgres and the Next.js build together can pass 2 GB of RAM
if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# The code
if [ ! -d /opt/intrafleet/.git ]; then
  git clone "$REPO" /opt/intrafleet
fi
chown -R ubuntu:ubuntu /opt/intrafleet

# "dc" = docker compose with the production settings, for every login
cat > /etc/profile.d/intrafleet.sh <<'ALIAS'
alias dc='docker compose -f /opt/intrafleet/docker-compose.yml -f /opt/intrafleet/deploy/docker-compose.prod.yml --project-directory /opt/intrafleet'
ALIAS

touch /opt/intrafleet/.server-setup-done
