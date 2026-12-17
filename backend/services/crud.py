"""Shared list/create/update for simple tenant records (never hard-deleted)."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from database import get_db
from dependencies import Tenant, require
from repositories import tenant as repo
from schemas.common import Page
from services import audit
from utils.errors import AppError, conflict


def plain(value):
    return str(value) if isinstance(value, uuid.UUID | Decimal | date | datetime) else value


def resource(
    router: APIRouter,
    path: str,
    model,
    create_schema,
    update_schema,
    out_schema,
    *,
    read: str,
    manage: str,
    search: tuple = (),
    refs: dict | None = None,  # field -> tenant model it must belong to
    unique: tuple = (),
    filters: tuple = (),
    order=None,
    on_create: dict | None = None,  # column -> callable(tenant)
    validate=None,  # callable(db, tenant, merged_values, row)
):
    refs = refs or {}
    kind = model.__tablename__
    columns = [c.name for c in model.__table__.columns]

    def check(db, tenant, data: dict, row=None):
        for field, target in refs.items():
            if data.get(field) and data[field] != getattr(row, field, None):
                found = repo.get_or_404(db, target, tenant.id, data[field])
                if getattr(found, "is_active", True) is False or getattr(found, "archived_at", None):
                    raise conflict("reference_archived", "The selected record is archived")
        for field in unique:
            if data.get(field) is not None:
                query = repo.scoped(model, tenant.id).where(getattr(model, field) == data[field])
                if row:
                    query = query.where(model.id != row.id)
                if db.scalar(query.limit(1)):
                    raise conflict("code_taken", "Value is already used")
        if validate:
            current = {c: getattr(row, c) for c in columns} if row else {}
            validate(db, tenant, {**current, **data}, row)

    def list_rows(
        request: Request,
        q: str | None = Query(None, max_length=100),
        page: int = Query(1, ge=1, le=100_000),
        page_size: int = Query(20, ge=1, le=500),
        tenant: Tenant = Depends(require(read)),
        db: Session = Depends(get_db),
    ):
        ordering = order if order is not None else model.created_at.desc()
        query = repo.scoped(model, tenant.id).order_by(ordering, model.id)
        if q and search:
            pattern = repo.contains(q)
            query = query.where(or_(*[getattr(model, c).ilike(pattern, escape="\\") for c in search]))
        for field in filters:
            value = request.query_params.get(field)
            if value:
                if field.endswith("_id"):
                    try:
                        value = uuid.UUID(value)
                    except ValueError:
                        raise AppError(422, "validation_error", "Invalid identifier") from None
                query = query.where(getattr(model, field) == value)
        items, total = repo.paginate(db, query, page, page_size)
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    def create(body: create_schema, tenant: Tenant = Depends(require(manage)), db: Session = Depends(get_db)):
        data = body.model_dump()
        check(db, tenant, data)
        extra = {k: fn(tenant) for k, fn in (on_create or {}).items()}
        row = model(organization_id=tenant.id, **data, **extra)
        db.add(row)
        db.flush()
        audit.record(db, f"{kind}.created", kind, row.id, actor_id=tenant.user.id, organization_id=tenant.id,
                     after={k: plain(v) for k, v in data.items()})
        db.commit()
        return row

    def update(entity_id: uuid.UUID, body: update_schema, tenant: Tenant = Depends(require(manage)),
               db: Session = Depends(get_db)):
        row = repo.get_or_404(db, model, tenant.id, entity_id)
        changes = body.model_dump(exclude_unset=True)
        table = model.__table__.columns
        if any(v is None and not table[k].nullable for k, v in changes.items()):
            raise AppError(422, "validation_error", "Field cannot be null")
        check(db, tenant, changes, row)
        before = {k: plain(getattr(row, k)) for k in changes}
        for key, value in changes.items():
            setattr(row, key, value)
        audit.record(db, f"{kind}.updated", kind, row.id, actor_id=tenant.user.id, organization_id=tenant.id,
                     before=before, after={k: plain(v) for k, v in changes.items()})
        db.commit()
        db.refresh(row)
        return row

    router.add_api_route(f"/{path}", list_rows, methods=["GET"], response_model=Page[out_schema], name=f"list_{kind}")
    router.add_api_route(f"/{path}", create, methods=["POST"], response_model=out_schema, status_code=201, name=f"create_{kind}")
    router.add_api_route(f"/{path}/{{entity_id}}", update, methods=["PATCH"], response_model=out_schema, name=f"update_{kind}")
