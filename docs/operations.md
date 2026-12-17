# Operations

## Backup
    docker compose exec -T db pg_dump -U govasset -Fc govasset > govasset-YYYYMMDD.dump
Encrypt backups, keep them off the host, and keep JWT_SECRET separately.

## Restore (test this regularly into a scratch database)
    docker compose exec -T db createdb -U govasset govasset_restore
    docker compose exec -T db pg_restore -U govasset -d govasset_restore --no-owner < govasset-YYYYMMDD.dump
This procedure has not been rehearsed yet.

## Deployment checklist
- ENVIRONMENT=production (requires COOKIE_SECURE=true and REDIS_URL).
- TLS reverse proxy in front of the frontend container; set FRONTEND_URL to the https address.
- Strong unique POSTGRES_PASSWORD and JWT_SECRET; do not run the demo seed.
- Behind another proxy, configure Nginx real_ip so rate limits see the client address.
- Monitor /api/v1/health/ready and collect the JSON logs from stdout.
- Migrations run on backend start; back up before upgrading.

Uploaded files (UPLOAD_DIR, the `uploads` volume) must be backed up together with the database.
