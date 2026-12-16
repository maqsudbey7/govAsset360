# Security design and limitations

No compliance with any Uzbek or international security, personal-data, e-signature or critical
infrastructure requirement is claimed. No independent assessment or penetration test has been done.

## Implemented
- Argon2id password hashing; 12+ character policy; forced change of temporary passwords.
- 15-minute JWT access tokens checked against the server-side session on every request.
- Single-use rotating refresh tokens in HttpOnly, SameSite=Strict cookies; reuse revokes the session.
- Custom-header CSRF guard on cookie-authenticated routes.
- Account lockout and per-IP rate limits on authentication routes.
- Deny-by-default permissions; validation errors never echo input.
- Audit records written in the same transaction as the change.

## Known limitations
- No multi-factor authentication or external identity provider.
- No PostgreSQL row-level security.
- Lockout can be used to lock a known account temporarily (denial of service).
- Audit triggers can be disabled by the database owner. Use a separate, less privileged application
  role and ship audit records to external storage for stronger guarantees.
- The application database user currently owns the schema.
- Without Redis, rate limits are per process (production requires REDIS_URL).
- No breached-password check; no data-retention or clean-up jobs for expired tokens and sessions.
- TLS is not configured; terminate it in front of Nginx before any real use.
- Uploads are checked by content signature and size, but not virus-scanned or encrypted at rest.
- Secrets come from environment variables; use a secret manager in production.
