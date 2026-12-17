"""Generic outbound accounting connector.

Sends not-yet-exported expenses as signed JSON to an endpoint chosen by the server operator.
It is not tied to any product; the receiving side verifies the HMAC signature and maps the rows.
The URL comes only from the environment, never from users, and serves one organization.
"""

import hashlib
import hmac
import json

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import get_settings
from dependencies import Tenant
from models import Expense
from services import audit
from utils import security
from utils.errors import AppError, conflict


def configured_for(tenant: Tenant) -> bool:
    s = get_settings()
    return bool(s.accounting_webhook_url and s.accounting_webhook_secret
                and s.accounting_organization == tenant.organization.slug)


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def send(db: Session, tenant: Tenant) -> int:
    if not configured_for(tenant):
        raise conflict("integration_not_configured", "The accounting connector is not configured")
    settings = get_settings()
    rows = db.scalars(
        select(Expense).where(Expense.organization_id == tenant.id, Expense.exported_at.is_(None))
        .order_by(Expense.on_date, Expense.id).limit(500).with_for_update(skip_locked=True)
    ).all()
    if not rows:
        return 0
    body = json.dumps(
        {
            "organization": tenant.organization.slug,
            "expenses": [
                {"id": str(e.id), "date": str(e.on_date), "kind": e.kind, "amount": str(e.amount),
                 "currency": e.currency, "description": e.description}
                for e in rows
            ],
        },
        ensure_ascii=False,
    ).encode()
    try:
        response = httpx.post(
            settings.accounting_webhook_url, content=body, timeout=15, follow_redirects=False,
            headers={"Content-Type": "application/json",
                     "X-GovAsset-Signature": sign(settings.accounting_webhook_secret, body)},
        )
    except httpx.HTTPError as exc:
        raise AppError(502, "integration_failed", "The accounting system could not be reached") from exc
    if not response.is_success:
        raise AppError(502, "integration_failed", "The accounting system rejected the data")
    for expense in rows:
        expense.exported_at = security.now()
    audit.record(db, "accounting.exported", "expense", actor_id=tenant.user.id, organization_id=tenant.id,
                 after={"count": len(rows)})
    db.commit()
    return len(rows)
