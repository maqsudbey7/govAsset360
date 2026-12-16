# GovAsset 360

State asset lifecycle management platform. An independent product: **not** an official government
system, and it has no integration with any government information system.

## Status: Phases 1 and 2 of 8

**Verification:** 70 backend tests pass and the main flows were walked through in a browser. Docker,
Redis and SMTP have not been run. See [docs/status.md](docs/status.md).

| Built | Not yet built |
| --- | --- |
| Sign-in, sessions, password reset, lockout, rate limiting | QR codes and physical inventory (3) |
| Organizations, branches, departments, users, roles, tenant isolation | Facility details and maintenance (4) |
| Asset registry, categories, buildings, rooms, employees | Warehouse, vehicles, contracts, expenses (5) |
| Approval workflow, append-only history, photos and documents | Valuation, notifications, audit viewer (6) |
| Search, filters, CSV/XLSX export, checked bulk import | Maps, AI, integrations (7) |
| Dashboard over live data; Uzbek, Russian, English | Full demo scenarios (8) |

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

- [Architecture and database](docs/architecture.md)
- [Roles and permissions](docs/permissions.md)
- [Security design and limitations](docs/security.md)
- [Operations: backup, restore, deployment](docs/operations.md)
- [Status and next steps](docs/status.md)

API reference: `/api/docs` (disabled when `ENVIRONMENT=production`).
