"""Members, roles, permissions and the dashboard."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from database import get_db
from dependencies import Principal, Tenant, get_active_principal, require
from models import Branch, Department, Membership, Role, User
from permissions.catalog import ADMIN_ROLE, PERMISSIONS
from repositories import tenant as repo
from schemas.access import (
    DashboardOut,
    MemberCreate,
    MemberOut,
    MemberUpdate,
    RoleCreate,
    RoleOut,
    RoleUpdate,
)
from schemas.common import Page
from services import access as service
from services import dashboard as dashboard_stats

router = APIRouter(tags=["access"])


@router.get("/permissions", response_model=list[str])
def permissions(_: Principal = Depends(get_active_principal)):
    return list(PERMISSIONS)


def _member(m: Membership) -> MemberOut:
    return MemberOut(
        id=m.id,
        user_id=m.user_id,
        email=m.user.email,
        full_name=m.user.full_name,
        role_id=m.role_id,
        role_code=m.role.code,
        role_name=m.role.name,
        department_id=m.department_id,
        is_active=m.is_active,
    )


@router.get("/organizations/{org_id}/members", response_model=Page[MemberOut])
def list_members(
    q: str | None = Query(None, max_length=100),
    role_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(20, ge=1, le=200),
    tenant: Tenant = Depends(require("users.read")),
    db: Session = Depends(get_db),
):
    query = (
        repo.scoped(Membership, tenant.id)
        .join(User, User.id == Membership.user_id)
        .order_by(User.full_name, Membership.id)
    )
    if q:
        pattern = repo.contains(q)
        query = query.where(
            or_(User.full_name.ilike(pattern, escape="\\"), User.email.ilike(pattern, escape="\\"))
        )
    if role_id:
        query = query.where(Membership.role_id == role_id)
    if department_id:
        query = query.where(Membership.department_id == department_id)
    items, total = repo.paginate(db, query, page, page_size)
    return {"items": [_member(m) for m in items], "total": total, "page": page, "page_size": page_size}


@router.post("/organizations/{org_id}/members", response_model=MemberOut, status_code=201)
def add_member(
    body: MemberCreate,
    tenant: Tenant = Depends(require("users.manage")),
    db: Session = Depends(get_db),
):
    return _member(service.add_member(db, tenant, body.model_dump()))


@router.patch("/organizations/{org_id}/members/{membership_id}", response_model=MemberOut)
def update_member(
    membership_id: uuid.UUID,
    body: MemberUpdate,
    tenant: Tenant = Depends(require("users.manage")),
    db: Session = Depends(get_db),
):
    return _member(
        service.update_member(db, tenant, membership_id, body.model_dump(exclude_unset=True))
    )


def _role(role: Role, count: int) -> RoleOut:
    return RoleOut(
        id=role.id,
        code=role.code,
        name=role.name,
        is_system=role.is_system,
        locked=role.code == ADMIN_ROLE,
        permissions=sorted(role.permission_codes),
        member_count=count,
    )


@router.get("/organizations/{org_id}/roles", response_model=list[RoleOut])
def list_roles(tenant: Tenant = Depends(require("roles.read")), db: Session = Depends(get_db)):
    counts = service.member_counts(db, tenant.id)
    roles = db.scalars(repo.scoped(Role, tenant.id).order_by(Role.is_system.desc(), Role.name))
    return [_role(r, counts.get(r.id, 0)) for r in roles]


@router.post("/organizations/{org_id}/roles", response_model=RoleOut, status_code=201)
def create_role(
    body: RoleCreate,
    tenant: Tenant = Depends(require("roles.manage")),
    db: Session = Depends(get_db),
):
    return _role(service.create_role(db, tenant, body.model_dump()), 0)


@router.patch("/organizations/{org_id}/roles/{role_id}", response_model=RoleOut)
def update_role(
    role_id: uuid.UUID,
    body: RoleUpdate,
    tenant: Tenant = Depends(require("roles.manage")),
    db: Session = Depends(get_db),
):
    role = service.update_role(db, tenant, role_id, body.model_dump(exclude_unset=True))
    return _role(role, service.member_counts(db, tenant.id).get(role.id, 0))


@router.delete("/organizations/{org_id}/roles/{role_id}", status_code=204)
def delete_role(
    role_id: uuid.UUID,
    tenant: Tenant = Depends(require("roles.manage")),
    db: Session = Depends(get_db),
):
    service.delete_role(db, tenant, role_id)


@router.get("/organizations/{org_id}/dashboard", response_model=DashboardOut)
def dashboard(
    department_id: uuid.UUID | None = None,
    acquired_from: date | None = None,
    acquired_to: date | None = None,
    tenant: Tenant = Depends(require("dashboard.read")),
    db: Session = Depends(get_db),
):
    """Live aggregate counts only. Individual member data is not exposed here."""

    def count(model, *conditions) -> int:
        query = select(func.count()).select_from(model)
        return db.scalar(query.where(model.organization_id == tenant.id, *conditions)) or 0

    by_role = db.execute(
        select(Role.code, Role.name, func.count(Membership.id))
        .join(Membership, Membership.role_id == Role.id)
        .where(Role.organization_id == tenant.id, Membership.is_active)
        .group_by(Role.id)
        .order_by(func.count(Membership.id).desc(), Role.name)
    )
    by_department = db.execute(
        select(Department.code, Department.name, func.count(Membership.id))
        .join(Membership, Membership.department_id == Department.id)
        .where(Department.organization_id == tenant.id, Membership.is_active)
        .group_by(Department.id)
        .order_by(func.count(Membership.id).desc(), Department.name)
        .limit(12)
    )
    stats = None
    if "assets.read" in tenant.permissions:
        stats = dashboard_stats.asset_stats(db, tenant.id, tenant.department_scope or department_id, acquired_from, acquired_to)
    operations = dashboard_stats.operation_stats(db, tenant)
    return {
        "operations": operations,
        "assets": stats,
        "departments": count(Department, Department.is_active),
        "branches": count(Branch, Branch.is_active),
        "active_members": count(Membership, Membership.is_active),
        "inactive_members": count(Membership, ~Membership.is_active),
        "members_without_department": count(
            Membership, Membership.is_active, Membership.department_id.is_(None)
        ),
        "members_by_role": [{"key": c, "label": n, "count": v} for c, n, v in by_role],
        "members_by_department": [{"key": c, "label": n, "count": v} for c, n, v in by_department],
    }
