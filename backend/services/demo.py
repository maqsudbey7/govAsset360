"""One-click demo reset. Nothing is deleted: the old demo organization is retired and a
fresh one is seeded, so audit and history stay append-only."""

import uuid

from sqlalchemy.orm import Session

from config import get_settings
from dependencies import Tenant
from services import audit
from utils.errors import forbidden


def reset(db: Session, tenant: Tenant) -> uuid.UUID:
    if not tenant.organization.is_demo or get_settings().environment == "production":
        raise forbidden("not_demo", "Only a demo organization can be reset")
    from utils.seed_demo import build

    old = tenant.organization
    slug = old.slug
    old.slug = f"{slug[:60]}-{uuid.uuid4().hex[:8]}"
    old.is_active = False
    audit.record(db, "demo.reset", "organization", old.id, actor_id=tenant.user.id, organization_id=old.id)
    db.flush()
    return build(db, slug, previous=old).id
