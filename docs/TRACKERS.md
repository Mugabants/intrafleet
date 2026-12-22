# Connecting Teltonika trackers (FMC150, FMC650, FMC920)

All three use the Teltonika protocol, which Traccar receives on **port 5027**. Each tracker is
identified by its **IMEI** (15 digits, on its label and in Teltonika Configurator).

How data flows: tracker (mobile data) → your public IP or server, port 5027 → Traccar → Intrafleet API → map.

---

## 1. Start Traccar on your PC

Needs Docker Desktop.

```powershell
cd C:\Users\salva\Documents\Projects\intrafleet\intrafleet
Copy-Item .env.example .env        # skip if you already have .env; then add the new lines from .env.example
# In .env set TRACCAR_DB_PASSWORD to a long random value, e.g.:
#   python -c "import secrets; print(secrets.token_hex(16))"
docker compose up -d db traccar
docker compose logs -f traccar     # Ctrl+C to stop watching
```

`traccar-db-init` runs first and creates Traccar's database inside the same Postgres.
Traccar's admin website is then at **http://localhost:8082**. The first account you register there becomes the Traccar admin.

## 2. Let the backend talk to Traccar

In `backend\.env` (the file the backend reads when you run `uvicorn` yourself):

```
DEMO_MODE=false
TRACCAR_BASE_URL=http://localhost:8082/api
TRACCAR_EMAIL=<the Traccar admin email>
TRACCAR_PASSWORD=<the Traccar admin password>
```

Restart the backend after changing it.

## 3. First test without a vehicle: your phone (optional)

Install the **Traccar Client** app. While the phone is on the same Wi-Fi as your PC, set its
server to `http://<your PC's local IP>:5055` (`ipconfig` shows it, e.g. 192.168.1.20). In the
Traccar website add a device with the app's identifier. If it shows up, Traccar is working.

## 4. Make the PC reachable from the internet

Trackers in vehicles use mobile data, so they need a **public** address that reaches port 5027 on your PC.

1. **Check for CGNAT.** Compare the WAN/Internet IP on your router's status page with the IP that
   a "what is my IP" site shows. If they differ, your provider shares one public IP between many
   customers, and port forwarding can't work. In that case, skip to `docs/DEPLOY.md` and use a
   small cloud server for Traccar instead. The same files work there.
2. **Forward the port** on your router: TCP **and** UDP 5027 → your PC's local IP, port 5027.
   Give your PC a fixed local IP (a DHCP reservation in the router) so the rule keeps working.
3. **Open Windows Firewall** (PowerShell as administrator):
   ```powershell
   New-NetFirewallRule -DisplayName "Traccar Teltonika TCP" -Direction Inbound -Protocol TCP -LocalPort 5027 -Action Allow
   New-NetFirewallRule -DisplayName "Traccar Teltonika UDP" -Direction Inbound -Protocol UDP -LocalPort 5027 -Action Allow
   ```
4. Check from outside with an online port checker on your public IP, port 5027.

Your home IP may change from time to time. If it does, update the trackers, or use a free dynamic-DNS
name. This is fine for testing. For real use, move to a server (`docs/DEPLOY.md`).

## 5. Point the trackers at your server

Each tracker needs a data SIM (PIN code turned off) and the SIM provider's **APN** (ask the provider).

**With Teltonika Configurator** (Windows, tracker connected by USB):
- **GPRS** tab: APN (plus APN user/password if your provider uses them).
- **GPRS → Server settings**: Domain = your public IP (later: your server's hostname), Port = `5027`, Protocol = `TCP`.
- **Data Acquisition → On Moving**: a *Min Period* of about 10–30 seconds gives a smooth live map.
  Shorter periods use more mobile data.
- If the ignition wire is connected to DIN1, set **System → Ignition Source** to DIN1, so ignition
  on/off is reported correctly.
- Save to the device.

**By SMS** (no computer needed). Send to the tracker's SIM number, starting with **two spaces**
if no SMS login/password is set:

```
  setparam 2001:<APN>;2004:<public IP or hostname>;2005:5027;2006:0
```

`2001` APN · `2004` server · `2005` port · `2006` protocol (0 = TCP). These IDs are the common Teltonika ones;
check them against your model's parameter list on wiki.teltonika-gps.com before sending.

## 6. Register each tracker and its vehicle

The usual way is the web app's **Admin > Trackers** page (Intrafleet admins only): **Add tracker** with its
IMEI, then **Assign** it to a client. See "Clients and Intrafleet admins" in the README.

The script below still works, for setting up from the command line. From the `backend` folder, once per tracker:

```powershell
python scripts\add_tracker.py --org-slug intrafleet --org-name "Intrafleet Tech" --admin-email you@example.com `
  --imei 350612345678901 --registration "ABC 1234" --name "Isuzu Truck 1" --model FMC650
```

- The first run creates the organization and the admin (asks for a password). After that, `--org-name`
  and `--admin-email` aren't needed.
- The script adds the tracker to Traccar and links it to the vehicle. Running it again is safe.
- Use an email that isn't the demo login: sign-in opens a user's first organization.

Sign in as that admin and open the dashboard. A tracker shows as Offline until it first connects.

## Troubleshooting

| What you see | Likely cause |
| --- | --- |
| Nothing in `docker compose logs traccar` when the tracker should be sending | Port not reachable: CGNAT, the router forward, Windows Firewall, or the wrong IP/port in the tracker |
| Log shows the connection, then **Unknown device** with an IMEI | Tracker not registered yet: add it in Admin > Trackers (or run `add_tracker.py`) with that IMEI |
| Device online in Traccar, but not on the Intrafleet map | `DEMO_MODE` still true, backend not restarted, or signed in to another organization |
| Online but no position | No GPS fix yet: the tracker needs open sky; first fix can take a few minutes |
| Ignition always unknown or wrong | Ignition source not set to the input the ignition wire is on |
| Backend shows "Traccar rejected credentials" | `TRACCAR_EMAIL` / `TRACCAR_PASSWORD` (or token) wrong in `backend\.env` |
