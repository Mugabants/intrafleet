# Intrafleet Tech

Multi-tenant fleet management on top of Traccar. **Early vertical slice — see DEVELOPMENT_CHECKLIST.md for exactly what is and isn't verified.**

## Local setup (Windows PowerShell)
```powershell
Copy-Item .env.example .env
# in .env: set SECRET_KEY and TRACCAR_DB_PASSWORD
#   python -c "import secrets; print(secrets.token_hex(32))"
docker compose up -d db traccar        # Postgres + Traccar (GPS server) on http://localhost:8082

# backend
cd backend
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest tests/unit            # pure logic (no DB needed)
python -m pytest tests/integration     # needs deps
uvicorn app.main:app --reload          # http://localhost:8000/docs

# frontend (new terminal)
cd frontend; npm install; npm run dev  # http://localhost:3000
```

- **Real trackers:** `docs/TRACKERS.md` (Teltonika setup, port forwarding, `scripts/add_tracker.py`).
- **Demo fleet instead:** `DEMO_MODE=true` in `backend/.env`, then `python seed_demo.py`.
- **Server deployment:** `docs/DEPLOY.md`.

## Layout
`backend/app/{core,analytics,traccar,api}` · `frontend/src/app` · `docs/ARCHITECTURE.md`

## Security notes
Traccar credentials are server-side only. Tenant scoping is enforced in `api/deps.py`; unknown/foreign ids return 404. Set `ENVIRONMENT=production` and a real `SECRET_KEY` (the app refuses to start otherwise).
