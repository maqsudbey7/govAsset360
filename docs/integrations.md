# Integration guide

| Connection | State |
|---|---|
| E-mail (SMTP) | Adapter with verified STARTTLS; configure SMTP_* |
| Accounting | Generic signed webhook (below); no specific product tested |
| AI summary | Claude API, off by default; AI_ENABLED and ANTHROPIC_API_KEY |
| Government, ERP, identity, GIS, SMS | **Not implemented** |

## Accounting webhook
Set ACCOUNTING_WEBHOOK_URL, ACCOUNTING_WEBHOOK_SECRET, ACCOUNTING_ORGANIZATION (slug). "Send to
accounting" posts unsent expenses as JSON: {organization, expenses:[{id, date, kind, amount, currency,
description}]} with `X-GovAsset-Signature: sha256=HMAC-SHA256(secret, raw body)`. A 2xx answer marks
them sent. The receiver should ignore ids it has already stored.

## REST API
OpenAPI at /api/docs (not in production). Sign in with POST /api/v1/auth/login and send
`Authorization: Bearer <token>`. There are no service accounts or API keys yet.

## New adapters
Put them in backend/integrations/, keep them off by default, and report "connected" only after they are
tested and authorised by the owner of the other system. Do not scrape government systems.
