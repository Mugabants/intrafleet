"""Write a production .env with fresh random passwords. Run on your PC from the project folder:

    python deploy/new-env.py            (writes deploy/.env.production)

Then fill in APP_DOMAIN (and the Traccar login once you've made it) and copy the file to the server
as /opt/intrafleet/.env. The file holds secrets: it's git-ignored, never commit it.
"""
import secrets
import sys
from pathlib import Path

TEMPLATE = """\
# Intrafleet production settings. Goes on the server as /opt/intrafleet/.env. Never commit this file.
ENVIRONMENT=production
DEMO_MODE=false

# The web address of the app, without https://  e.g. app.yourdomain.com
# No domain yet? Use your server's static IP with dashes: app.13-245-10-7.sslip.io
APP_DOMAIN=

# Random values made by deploy/new-env.py. POSTGRES_PASSWORD can't be changed after the first start.
SECRET_KEY={secret}
POSTGRES_PASSWORD={pg}
TRACCAR_DB_PASSWORD={traccar_db}

# The Traccar admin login you register after the first start (docs/DEPLOY-AWS.md, step 6)
TRACCAR_EMAIL=
TRACCAR_PASSWORD=

# Speed alert emails: the Gmail app password for SMTP_USER (README, "Speed alerts"). Empty = in-app alerts only.
SMTP_USER=intrafleet4@gmail.com
SMTP_PASSWORD=

ACCESS_TOKEN_MINUTES=15
REFRESH_TOKEN_DAYS=14
NEXT_PUBLIC_MAP_STYLE=
"""


def main(argv: list[str]) -> int:
    out = Path(argv[0]) if argv else Path(__file__).resolve().parent / ".env.production"
    if out.exists():
        print(f"{out} already exists. Delete it first if you really want new passwords.")
        return 1
    out.write_text(TEMPLATE.format(secret=secrets.token_hex(32), pg=secrets.token_hex(16),
                                   traccar_db=secrets.token_hex(16)), encoding="utf-8", newline="\n")
    print(f"Wrote {out}. Fill in APP_DOMAIN, then copy it to the server as /opt/intrafleet/.env")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
