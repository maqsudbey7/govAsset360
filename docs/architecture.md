# Architecture

Modular monolith: React SPA -> Nginx -> FastAPI -> PostgreSQL (Redis for rate limiting).

## Backend layers
| Folder | Responsibility |
| --- | --- |
| routers/ | HTTP shape and permission declaration |
| schemas/ | Pydantic input/output; inputs reject unknown fields |
| services/ | Business rules, transactions, audit |
| repositories/ | Tenant-scoped queries |
| models/, migrations/ | SQLAlchemy models and Alembic revisions |
| dependencies.py, permissions/ | Authentication, tenant resolution, permission catalog |
| integrations/ | Outbound adapters (currently SMTP only) |
| tasks/ | Reserved for background jobs; Celery is not set up yet |

## Tenant isolation
1. Tenant routes are under /organizations/{org_id}; get_tenant checks an active membership and
   returns 404 to non-members.
2. Tenant rows are loaded through repositories that filter on organization_id.
3. Composite foreign keys (id, organization_id) make cross-tenant references impossible in the database.
PostgreSQL row-level security is not enabled; a query that skips the repository would not be caught
by the database.

## Database
| Table | Notes |
| --- | --- |
| organizations | profile, settings (JSON), demo flag |
| branches, departments | per organization; departments form a tree; archived, not deleted |
| users | global identity, Argon2id hash |
| roles, role_permissions | per organization |
| memberships | user + organization + role + department |
| auth_sessions, refresh_tokens, password_reset_tokens | token hashes only |
| audit_logs | append-only via triggers |
