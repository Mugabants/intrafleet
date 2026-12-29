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
  - `app.yourdomain` → the website. On Cloudflare, use **DNS only** (grey cloud): behind the proxy, the sign-in limits would see Cloudflare's address instead of each visitor's.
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
Other addresses (the bare domain, `www`, an old address) can go in `REDIRECT_DOMAINS`, with commas between them; they send people to `APP_DOMAIN`.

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

To have it open without a command on a Windows PC, keep the tunnel running from sign-in with `deploy/traccar-tunnel.ps1`
(it reconnects by itself), then browse to http://127.0.0.1:8083. In PowerShell, from the project folder:

```powershell
$run = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PWD\deploy\traccar-tunnel.ps1`" -Server ubuntu@SERVER -Key `"$HOME\.ssh\KEY`""
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)
# at sign-in, and checked every 5 minutes in case it has quit
$when = (New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"), (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5))
Register-ScheduledTask 'Intrafleet Traccar connection' -Action (New-ScheduledTaskAction -Execute powershell.exe -Argument $run) -Trigger $when -Settings $settings
```
Put its login in the server's `.env` as `TRACCAR_EMAIL` and `TRACCAR_PASSWORD`, then `dc up -d backend`.

## 5. Register trackers and point them at the server

```bash
dc exec backend python scripts/add_tracker.py --org-slug intrafleet --org-name "Intrafleet Tech" \
  --admin-email you@example.com --imei 350612345678901 --registration "ABC 1234" --name "Isuzu Truck 1" --model FMC650
```

Then set each tracker's server to `gps.yourdomain`, port `5027` (Configurator or SMS, see `docs/TRACKERS.md`).

## Backups

Both databases (the app's and Traccar's) live in the one Postgres. `deploy/backup.sh` dumps both, checks that the dumps are
readable, and keeps the newest 14 backups in `/var/backups/intrafleet`, one folder per backup.

**Install on the server** (daily at 00:30 UTC, 02:30 in Harare; run the `install` line again if the script changes):

```bash
sudo install -m 755 /opt/intrafleet/deploy/backup.sh /usr/local/bin/intrafleet-backup
sudo install -d -o $USER -g $USER -m 700 /var/backups/intrafleet
echo "30 0 * * * $USER /usr/local/bin/intrafleet-backup >> /var/backups/intrafleet/backup.log 2>&1" | sudo tee /etc/cron.d/intrafleet-backup
```

Run `intrafleet-backup` to make one straight away. Results are in `/var/backups/intrafleet/backup.log`.

**Copy them to a Windows PC.** A backup only on the server is lost with it. `deploy/fetch-backups.ps1` copies new backups over
SSH, checks each one and keeps the newest 60. It shows a warning if no backup from the last 3 days has arrived. Try it, then
run the same command daily from Task Scheduler:

```powershell
powershell -ExecutionPolicy Bypass -File deploy\fetch-backups.ps1 -Server ubuntu@SERVER -Key $HOME\.ssh\KEY -Folder C:\path\to\backups
```

The backups hold customer data, so keep that folder private. They don't include the server's `.env` (its passwords): keep a
copy of that file in a password manager.

**Restore.** This replaces the current data with the backup's. From `/opt/intrafleet` (`dc` is the alias from the setup steps):

```bash
B=/var/backups/intrafleet/2026-12-23_213902   # the backup to restore
intrafleet-backup                             # keep a copy of the current data first
dc stop backend traccar
for db in intrafleet traccar; do dc exec -T db pg_restore -U intrafleet -d $db --clean --if-exists --exit-on-error < $B/$db.dump; done
dc up -d
```

On a new server, finish the setup first so both databases exist. Use the old `.env`, or the app can't sign in to Traccar.

## Reach an AWS server without an open SSH port

Optional, for a server on EC2. AWS Session Manager carries SSH from any network, so the firewall needs no SSH rule for your
PC. It is free on EC2.

1. Give the server an IAM role with only `AmazonSSMManagedInstanceCore`, then run `sudo snap restart amazon-ssm-agent` on it.
2. Create an IAM user for the PC, without console access, with only this policy (fill in the capitals):

   ```json
   {"Version": "2012-10-17", "Statement": [
     {"Effect": "Allow", "Action": "ssm:StartSession", "Resource": [
       "arn:aws:ec2:REGION:ACCOUNT:instance/INSTANCE_ID", "arn:aws:ssm:*:*:document/AWS-StartSSHSession"]},
     {"Effect": "Allow", "Action": ["ssmmessages:OpenDataChannel", "ssm:ResumeSession", "ssm:TerminateSession"],
      "Resource": "arn:aws:ssm:*:*:session/*",
      "Condition": {"StringEquals": {"ssm:resourceTag/aws:ssmmessages:session-id": "${aws:userid}"}}}]}
   ```

3. On the PC, install the AWS CLI and the Session Manager plugin, create an access key for that user and enter it with
   `aws configure --profile intrafleet`.
4. Add this to `~/.ssh/config`:

   ```
   Host intrafleet
     HostName INSTANCE_ID
     User ubuntu
     IdentityFile ~/.ssh/KEY
     ServerAliveInterval 15
     ProxyCommand C:\Progra~1\Amazon\AWSCLIV2\aws.exe ssm start-session --target %h --document-name AWS-StartSSHSession --parameters portNumber=%p --profile intrafleet
   ```

`ssh intrafleet` now works, and so does `-Server intrafleet` in the two scripts in this guide. Once it does, remove the PC's
SSH rule from the security group.

## An admin lost their phone

Try these in order:

1. **A recovery code.** On the sign-in page choose "Use a recovery code" and enter one of the saved codes. Then press the
   shield button and **Change phone or app**, which takes a second recovery code.
2. **A code by email.** On the sign-in page choose "Email me a code". Then press the shield button, **Change phone or
   app**, and "Email me a code" again. Emailed codes don't work right after a password reset by email, until you have
   signed in once with the app or a recovery code.
3. **Another Intrafleet admin.** Admin > Admins > **Reset two-step**. First make sure it's really them asking, for
   example by calling them. They sign in with their password and connect the new phone.
4. **The server**, when there is no other admin:

   ```bash
   dc exec backend python scripts/reset_two_step.py you@example.com
   ```

## Updating

```bash
cd /opt/intrafleet && git pull
dc up -d --build
```

Traccar is pinned to major version 6 (`traccar/traccar:6`). Read Traccar's release notes before moving to a new major version.

## Road and town names

Clicking a vehicle shows the road it is on, or while it is parked the last road it drove on. The names come from a
map file that ships with the backend (`backend/app/roads/roads.bin.gz`), so no vehicle position is sent to anyone. It
covers Zimbabwe only; elsewhere the road says "Unavailable". Towns and districts work the same way
(`backend/app/places/places.json.gz`): they name the area a vehicle is in, and the towns it enters after leaving its zone.
To pick up newly named roads and places, rebuild the files on a PC as described at the top of
`backend/scripts/build_roads.py` and `backend/scripts/build_places.py`, commit them and update the server.

Map data © OpenStreetMap contributors, available under the Open Database Licence (openstreetmap.org/copyright).

## Moving from your PC

Re-register the trackers with `add_tracker.py` on the server and change their server address to
`gps.yourdomain`. Changing the address by SMS works remotely, while the trackers are still in the vehicles.
