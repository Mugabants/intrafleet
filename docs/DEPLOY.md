# Deploying Intrafleet to a server

One Linux server runs everything with Docker: Postgres, Traccar, the API, the website, and Caddy
for HTTPS. Trackers connect straight to the server on port 5027.

| Open to the internet | Private (inside the server only) |
| --- | --- |
| 80, 443: website and API through Caddy (HTTPS) | Postgres |
| 5027 TCP+UDP: Teltonika trackers | API (8000), website (3000) |
| 22: SSH | Traccar admin website (8082, via SSH tunnel) |

## You need

- A server running the latest Ubuntu LTS, with **at least 2 GB RAM** (Traccar, Postgres and the website build).
  Any VPS provider works (Hetzner, DigitalOcean, Vultr...).
- A domain name. Two records point at the server's IP:
  - `app.yourdomain` → the website. On Cloudflare this one can be proxied (orange cloud); set SSL/TLS mode to **Full (strict)**.
  - `gps.yourdomain` → for the trackers. On Cloudflare this one must be **DNS only** (grey cloud): Cloudflare's proxy doesn't pass tracker traffic.

## 1. Prepare the server

```bash
ssh root@<server-ip>
curl -fsSL https://get.docker.com | sh          # Docker Engine + Compose plugin
docker compose version                           # needs 2.24 or newer

ufw allow 22/tcp && ufw allow 80/tcp && ufw allow 443/tcp && ufw allow 443/udp
ufw allow 5027/tcp && ufw allow 5027/udp
ufw enable
```

Docker can publish ports past ufw, so this file only publishes the ports above. Keep it that way.

## 2. Get the code and settings onto the server

```bash
git clone <your repository> /opt/intrafleet && cd /opt/intrafleet
cp .env.example .env && nano .env
```

Set at least:

```
ENVIRONMENT=production
SECRET_KEY=<openssl rand -hex 32>
POSTGRES_PASSWORD=<openssl rand -hex 16>
TRACCAR_DB_PASSWORD=<openssl rand -hex 16>
APP_DOMAIN=app.yourdomain
DEMO_MODE=false
```

`POSTGRES_PASSWORD` is fixed when the database is first created. Changing it in `.env` later
doesn't change the database's password.

## 3. Start everything

```bash
docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml up -d --build
docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml ps
```

Caddy fetches the HTTPS certificate for `APP_DOMAIN` on first start. The domain must already point at the server.

To save typing, add to `~/.bashrc`:
```bash
alias dc='docker compose -f /opt/intrafleet/docker-compose.yml -f /opt/intrafleet/deploy/docker-compose.prod.yml'
```

## 4. Set up Traccar's admin account

The Traccar website is not public. Reach it through an SSH tunnel from your PC:

```powershell
ssh -L 8082:localhost:8082 root@<server-ip>
```

Then open http://localhost:8082 on your PC and register the first account (it becomes the Traccar admin).
Put its login in the server's `.env` as `TRACCAR_EMAIL` and `TRACCAR_PASSWORD`, then `dc up -d backend`.

## 5. Register trackers and point them at the server

```bash
dc exec backend python scripts/add_tracker.py --org-slug intrafleet --org-name "Intrafleet Tech" \
  --admin-email you@example.com --imei 350612345678901 --registration "ABC 1234" --name "Isuzu Truck 1" --model FMC650
```

Then set each tracker's server to `gps.yourdomain`, port `5027` (Configurator or SMS, see `docs/TRACKERS.md`).

## Backups

Both databases live in the one Postgres. A daily dump (add with `crontab -e`):

```bash
0 2 * * * cd /opt/intrafleet && mkdir -p backups && docker compose exec -T db pg_dump -U intrafleet -Fc intrafleet > backups/app-$(date +\%F).dump && docker compose exec -T db pg_dump -U intrafleet -Fc traccar > backups/traccar-$(date +\%F).dump && find backups -name '*.dump' -mtime +14 -delete
```

Copy `backups/` off the server regularly (another machine or object storage). A backup only on the same server is lost with it.

## Updating

```bash
cd /opt/intrafleet && git pull
dc up -d --build
```

Traccar is pinned to major version 6 (`traccar/traccar:6`). Read Traccar's release notes before moving to a new major version.

## Moving from your PC

Re-register the trackers with `add_tracker.py` on the server and change their server address to
`gps.yourdomain`. Changing the address by SMS works remotely, while the trackers are still in the vehicles.
