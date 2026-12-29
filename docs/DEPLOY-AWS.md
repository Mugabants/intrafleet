# Putting Intrafleet on AWS

This uses **Amazon Lightsail**: one server with a fixed monthly price, a fixed IP and a simple firewall.
It runs everything from [DEPLOY.md](DEPLOY.md) (Postgres, Traccar, the API, the website and HTTPS) with Docker.
Once it's up, trackers send straight to the server, so the playit.gg tunnel isn't needed any more.

What you'll have at the end:

- `https://app.yourdomain` (or a free `sslip.io` address): the web app, with HTTPS
- `gps.yourdomain` (or the server's IP), port 5027: where trackers send their data
- your own Intrafleet admin login

## 1. Sign in to AWS

Sign in at <https://lightsail.aws.amazon.com>, or create an AWS account there (AWS asks for a card and a phone number).

## 2. Create the server

In Lightsail, **Create instance**:

1. **Region:** the one closest to your vehicles. If Africa (Cape Town) isn't in the list, pick the nearest one offered.
2. **Platform:** Linux/Unix. **Blueprint:** OS Only, **Ubuntu 24.04 LTS** (or the newest Ubuntu LTS shown).
3. **Add launch script:** paste the whole of [`deploy/aws/server-setup.sh`](../deploy/aws/server-setup.sh).
   On first boot it installs Docker, adds swap and downloads the code to `/opt/intrafleet`.
4. **Plan:** the one with **2 GB RAM** (about $12 a month; check the price shown). Smaller plans run out of memory.
5. **Name:** `intrafleet`. Create it.

## 3. Fixed IP and open ports

On the instance's **Networking** tab:

1. **Attach a static IP** (create one if asked). It's free while attached. Note the IP.
2. Under **IPv4 Firewall**, keep SSH (22) and HTTP (80), and add:

| Application | Protocol | Port | For |
| --- | --- | --- | --- |
| HTTPS | TCP | 443 | the web app |
| Custom | TCP | 5027 | trackers |
| Custom | UDP | 5027 | trackers (the FMC920 sends over UDP) |

## 4. Choose the address

**With a domain:** at your domain's DNS, add two `A` records pointing at the static IP:
`app` (the web app) and `gps` (the trackers). Then `APP_DOMAIN=app.yourdomain.com`.
On Cloudflare, set both to **DNS only** (grey cloud), so Caddy can get its certificate and see visitors' real addresses.

To make the bare domain and `www` work too, add `A` records for `@` and `www` with the same IP, and set
`REDIRECT_DOMAINS=yourdomain.com, www.yourdomain.com`. They send people to `APP_DOMAIN`.

**Changing the address later:** point the new name at the server first, then set `APP_DOMAIN` to it, add the old
address to `REDIRECT_DOMAINS`, and run `dc up -d --no-deps backend caddy`. Old links keep working, and everyone signs in once more.

**Without a domain:** use the free sslip.io name for your IP, with dashes:
for IP `13.245.10.7` that's `APP_DOMAIN=app.13-245-10-7.sslip.io`, and trackers use the IP itself.

## 5. Settings file

On your PC, `deploy/.env.production` holds fresh random passwords (make a new one with
`python deploy/new-env.py` if it's missing). Open it and fill in `APP_DOMAIN`. Leave the Traccar login empty for now.
For speed alert and invitation emails, add `SMTP_USER=intrafleet4@gmail.com` and `SMTP_PASSWORD=` followed by the Gmail app
password (see the README's "Speed and zone alerts"); without it alerts still show in the app, and
invitation links have to be copied and sent by hand.

On the server: in Lightsail, click the instance's **Connect using SSH** (a terminal in the browser). Then:

```bash
ls /opt/intrafleet/.server-setup-done   # if "No such file", setup is still running: wait a minute
nano /opt/intrafleet/.env               # paste the whole of deploy/.env.production, then Ctrl+O, Enter, Ctrl+X
```

## 6. Start it

Close the browser terminal and open a new one (so the `dc` shortcut and Docker access apply), then:

```bash
dc up -d --build        # the first build takes about 10 minutes
dc ps                   # all services "running"; traccar-db-init "exited (0)" is normal
```

Open `https://<APP_DOMAIN>`. The first visit can take a minute while the HTTPS certificate is issued.

### Traccar's admin login

The Traccar website stays private. Reach it from your PC through SSH:

1. In Lightsail, **Account > SSH keys**, download the default key for your region (a `.pem` file).
2. On your PC:

```powershell
ssh -i "$HOME\Downloads\LightsailDefaultKey.pem" -L 8082:localhost:8082 ubuntu@<static-ip>
```

3. With that window open, browse to <http://localhost:8082> and register: the first account becomes Traccar's admin.
4. Put that email and password in `/opt/intrafleet/.env` (`TRACCAR_EMAIL`, `TRACCAR_PASSWORD`) and run `dc up -d backend`.

## 7. Your admin login

```bash
dc exec backend python scripts/make_admin.py you@example.com
```

It prints a one-time link. Open it, choose a password, connect an authenticator app on your phone, save the recovery
codes, and you're in the Admin area. From there:
**Clients > New client** for each company (and Intrafleet Tech for your test car), then **Trackers > Add tracker**
with the IMEI and **Assign** it.

## 8. Point the trackers at the server

Change each tracker's server to `gps.yourdomain` (or the static IP), port `5027`, the same way you set it up for the
tunnel: SMS or the Teltonika Configurator (see [TRACKERS.md](TRACKERS.md)). SMS works while the tracker is in the vehicle.
The tracker shows as online in Admin > Trackers once its first report arrives.

## Backups and updates

- **Snapshots:** on the instance's **Snapshots** tab, turn on **automatic snapshots** (a small extra monthly cost).
  A snapshot restores the whole server.
- **Database backups:** the daily backup and the copy to a PC in [DEPLOY.md](DEPLOY.md#backups) work here too.
- **Updating** after new code is pushed to GitHub: `cd /opt/intrafleet && git pull && dc up -d --build`.

## What doesn't move from your PC

The PC uses its own database (`backend/dev.db`) and its own Traccar. Clients, vehicles and users are made again on the
server in the Admin area, and trip history recorded on the PC stays on the PC.
