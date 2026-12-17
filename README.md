# GovAsset 360

State asset lifecycle management platform. An independent product: **not** an official government
system, and it has no integration with any government information system.

## Status

Modules for all eight planned phases are implemented, with the limits listed in [docs/status.md](docs/status.md).
96 backend tests pass. The Docker stack builds and starts in CI; it has not been run on a real server.

Assets and QR codes, inventory checks (offline scanning), approvals, maintenance and schedules, warehouse,
vehicles, contracts, expenses, valuation estimates, notifications, audit, reports, building navigator,
roles and tenant isolation. Uzbek, Russian, English.

## Run with Docker

Copy `.env.example` to `.env`, fill in `POSTGRES_PASSWORD`, `JWT_SECRET` and `DEMO_PASSWORD`, set
`COOKIE_SECURE=false` if serving plain HTTP on localhost, then:

```sh
docker compose up -d --build
docker compose exec backend python -m utils.seed_demo
docker compose exec backend python -m utils.cli create-platform-admin --email you@example.com --name "Your Name"
```

Open http://localhost:8080.

## Run locally (without Docker)

Needs Python 3.12+, Node 22+ and PostgreSQL. Put `DATABASE_URL`, `JWT_SECRET`,
`COOKIE_SECURE=false` and `DEMO_PASSWORD` in `backend/.env`.

```sh
cd backend
python -m venv .venv          # on Windows keep the path short (under 260 characters)
.venv/Scripts/activate        # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
python -m utils.seed_demo     # reads DEMO_PASSWORD from the environment, not from .env
uvicorn main:app --reload
```

```sh
cd frontend
npm ci
npm run dev                   # http://localhost:5173
```

Demo accounts are `admin@`, `director@`, `assets@`, `viewer@` and others at `demo.example.com`
(full list in `backend/utils/seed_demo.py`); the password is your `DEMO_PASSWORD`.

## Tests

The test run **drops and recreates the schema** of the database you point it at. Its name must end
in `_test`.

```sh
cd backend
TEST_DATABASE_URL=postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/govasset_test pytest
```

PowerShell: `$env:TEST_DATABASE_URL = "..."; pytest`

## Documentation

[User guide](docs/user-guide.md) · [Demo guide](docs/demo-guide.md) · [Architecture](docs/architecture.md) ·
[Database](docs/database.md) · [Roles](docs/permissions.md) · [Security](docs/security.md) ·
[Operations](docs/operations.md) · [Deployment](docs/deploy.md) · [Integrations](docs/integrations.md) · [Status](docs/status.md)

API reference: `/api/docs` (disabled when `ENVIRONMENT=production`).
