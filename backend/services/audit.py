import uuid

from sqlalchemy.orm import Session

from models import AuditLog
from utils.context import request_meta


def record(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: object = None,
    *,
    actor_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
    before: dict | None = None,
    after: dict | None = None,
) -> None:
    """Adds the entry to the caller's transaction, so the change and its audit commit together.

    Callers must never pass secrets (passwords, hashes, tokens) in before/after.
    """
    db.add(
        AuditLog(
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            actor_id=actor_id,
            organization_id=organization_id,
            before=before,
            after=after,
            request_meta=request_meta.get(),
        )
    )
