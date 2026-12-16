"""The only way routers and services load tenant-owned rows: always filtered by organization."""

import uuid
from typing import TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from models.base import TenantOwned
from utils.errors import not_found

T = TypeVar("T", bound=TenantOwned)


def scoped(model: type[T], organization_id: uuid.UUID) -> Select[tuple[T]]:
    return select(model).where(model.organization_id == organization_id)


def get_or_404(db: Session, model: type[T], organization_id: uuid.UUID, entity_id: uuid.UUID) -> T:
    row = db.scalar(scoped(model, organization_id).where(model.id == entity_id))
    if row is None:
        raise not_found()
    return row


def paginate(db: Session, query: Select, page: int, page_size: int) -> tuple[list, int]:
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    rows = db.scalars(query.limit(page_size).offset((page - 1) * page_size)).unique().all()
    return list(rows), total


def contains(value: str) -> str:
    """ILIKE pattern with user wildcards escaped (use with escape='\\\\')."""
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
