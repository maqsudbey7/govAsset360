# Server deployment

The CI workflow (`.github/workflows/ci.yml`) builds and starts the base Docker stack on GitHub; check
that it is green before deploying. The HTTPS overlay is only validated there, and **no deployment to a
real server has been tried yet**.

## One Linux server with HTTPS
1. A VPS with Docker (about 1 CPU, 2 GB RAM, 20 GB disk for a small organization) and a domain pointing to it.
2. `git clone`, then `cp .env.example .env`; set POSTGRES_PASSWORD, JWT_SECRET, DOMAIN.
3. `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`
4. `docker compose exec backend python -m utils.cli create-platform-admin --email you@example.com --name "Name"`
5. Open https://DOMAIN. The phone camera works only over HTTPS.

Backups: docs/operations.md.

## Phone test checklist (not yet done on real hardware)
- Open the HTTPS address on the phone, sign in, Scan QR, allow the camera.
- Print one label sheet, check size and contrast, scan a printed label.
- Turn on flight mode, record a check, reconnect, confirm it syncs.

## Optional connections
- AI summary: AI_ENABLED=true and ANTHROPIC_API_KEY. Totals and finding titles (including item names) leave the server.
- Accounting: ACCOUNTING_WEBHOOK_URL, _SECRET and _ORGANIZATION. The receiver checks
  `X-GovAsset-Signature: sha256=HMAC(secret, body)` and answers 2xx. Records are sent once.
- E-mail: SMTP_*; the server certificate is verified (SMTP_CA_FILE for a private CA).
