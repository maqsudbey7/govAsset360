"""Categories, buildings, rooms and employees (the things assets point to)."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from database import get_db
from dependencies import Tenant, require
from models import Asset, AssetCategory, Branch, Building, Department, Employee, Room
from repositories import tenant as repo
from schemas.asset import (
    BuildingCreate,
    BuildingOut,
    BuildingUpdate,
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    EmployeeCreate,
    EmployeeOut,
    EmployeeUpdate,
    RoomCreate,
    RoomOut,
    RoomUpdate,
)
from schemas.common import Page
from services import audit
from services.organizations import snapshot
from utils.errors import AppError, conflict

router = APIRouter(prefix="/organizations/{org_id}", tags=["registry"])

REFERENCES = {"branch_id": Branch, "department_id": Department, "building_id": Building}
NOT_NULL = ("name", "code", "floor", "is_active")


def _check_links(db: Session, tenant: Tenant, data: dict) -> None:
    for field, model in REFERENCES.items():
        if data.get(field):
            if not repo.get_or_404(db, model, tenant.id, data[field]).is_active:
                raise conflict("reference_archived", "The selected record is archived")


def _ensure_unique(db: Session, model, tenant: Tenant, data: dict, row=None) -> None:
    if "code" not in data:
        return
    query = repo.scoped(model, tenant.id).where(model.code == data["code"])
    if model is Room:
        query = query.where(Room.building_id == (row.building_id if row else data["building_id"]))
    if row:
        query = query.where(model.id != row.id)
    if db.scalar(query):
        raise conflict("code_taken", "Code is already used")


def _in_use(db: Session, model, tenant: Tenant, row) -> bool:
    active_assets = repo.scoped(Asset, tenant.id).where(Asset.archived_at.is_(None), Asset.status != "DISPOSED")
    if model is Building:
        return bool(db.scalar(repo.scoped(Room, tenant.id).where(Room.building_id == row.id, Room.is_active).limit(1)))
    column = {AssetCategory: Asset.category_id, Room: Asset.room_id, Employee: Asset.employee_id}[model]
    return bool(db.scalar(active_assets.where(column == row.id).limit(1)))


def _audit(db, tenant, row, action, data, before=None):
    kind = type(row).__tablename__
    audit.record(
        db,
        f"{kind}.{action}",
        kind,
        row.id,
        actor_id=tenant.user.id,
        organization_id=tenant.id,
        before=before,
        after=snapshot(row, list(data)),
    )


def _register(path: str, model, create_schema, update_schema, out_schema, read: str, manage: str, searchable):
    """The four resources share list/create/update behaviour; rows are archived, never deleted."""

    def list_rows(
        q: str | None = Query(None, max_length=100),
        active: bool | None = None,
        building_id: uuid.UUID | None = None,
        page: int = Query(1, ge=1, le=100_000),
        page_size: int = Query(20, ge=1, le=500),
        tenant: Tenant = Depends(require(read)),
        db: Session = Depends(get_db),
    ):
        query = repo.scoped(model, tenant.id).order_by(model.name, model.id)
        if q:
            pattern = repo.contains(q)
            query = query.where(or_(*[getattr(model, c).ilike(pattern, escape="\\") for c in searchable]))
        if active is not None:
            query = query.where(model.is_active.is_(active))
        if building_id and model is Room:
            query = query.where(Room.building_id == building_id)
        items, total = repo.paginate(db, query, page, page_size)
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    def create(body: create_schema, tenant: Tenant = Depends(require(manage)), db: Session = Depends(get_db)):
        data = body.model_dump()
        _check_links(db, tenant, data)
        _ensure_unique(db, model, tenant, data)
        row = model(organization_id=tenant.id, **data)
        db.add(row)
        db.flush()
        _audit(db, tenant, row, "created", data)
        db.commit()
        return row

    def update(
        entity_id: uuid.UUID,
        body: update_schema,
        tenant: Tenant = Depends(require(manage)),
        db: Session = Depends(get_db),
    ):
        row = repo.get_or_404(db, model, tenant.id, entity_id)
        changes = body.model_dump(exclude_unset=True)
        if any(changes.get(f, "") is None for f in NOT_NULL):
            raise AppError(422, "validation_error", "Field cannot be null")
        _check_links(db, tenant, {k: v for k, v in changes.items() if v != getattr(row, k)})
        _ensure_unique(db, model, tenant, changes, row)
        if changes.get("is_active") is False and row.is_active and _in_use(db, model, tenant, row):
            raise conflict("in_use", "Still used by active records")
        before = snapshot(row, list(changes))
        for key, value in changes.items():
            setattr(row, key, value)
        _audit(db, tenant, row, "updated", changes, before)
        db.commit()
        return row

    router.add_api_route(f"/{path}", list_rows, methods=["GET"], response_model=Page[out_schema])
    router.add_api_route(f"/{path}", create, methods=["POST"], response_model=out_schema, status_code=201)
    router.add_api_route(f"/{path}/{{entity_id}}", update, methods=["PATCH"], response_model=out_schema)


_register("categories", AssetCategory, CategoryCreate, CategoryUpdate, CategoryOut, "assets.read", "categories.manage", ("name", "code"))
_register("buildings", Building, BuildingCreate, BuildingUpdate, BuildingOut, "locations.read", "locations.manage", ("name", "code"))
_register("rooms", Room, RoomCreate, RoomUpdate, RoomOut, "locations.read", "locations.manage", ("name", "code"))
_register("employees", Employee, EmployeeCreate, EmployeeUpdate, EmployeeOut, "employees.read", "employees.manage", ("name", "code"))
