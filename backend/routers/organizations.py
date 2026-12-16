import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from database import get_db
from dependencies import (
    Principal,
    Tenant,
    get_active_principal,
    get_platform_admin,
    require,
)
from models import Branch, Department, Membership, Organization
from repositories import tenant as repo
from schemas.common import Page
from schemas.organization import (
    BranchCreate,
    BranchOut,
    BranchUpdate,
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    OrganizationCreate,
    OrganizationOut,
    OrganizationUpdate,
)
from services import audit
from services import organizations as service
from utils.errors import AppError

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.get("", response_model=list[OrganizationOut])
def list_organizations(
    principal: Principal = Depends(get_active_principal), db: Session = Depends(get_db)
):
    query = select(Organization).order_by(Organization.name)
    if not principal.user.is_platform_admin:
        query = query.join(Membership, Membership.organization_id == Organization.id).where(
            Membership.user_id == principal.user.id, Membership.is_active, Organization.is_active
        )
    return db.scalars(query).all()


@router.post("", response_model=OrganizationOut, status_code=201)
def create_organization(
    body: OrganizationCreate,
    principal: Principal = Depends(get_platform_admin),
    db: Session = Depends(get_db),
):
    return service.create_organization(db, principal.user.id, body.model_dump())


@router.get("/{org_id}", response_model=OrganizationOut)
def get_organization(tenant: Tenant = Depends(require("organization.read"))):
    return tenant.organization


@router.patch("/{org_id}", response_model=OrganizationOut)
def update_organization(
    body: OrganizationUpdate,
    tenant: Tenant = Depends(require("organization.update")),
    db: Session = Depends(get_db),
):
    changes = body.model_dump(exclude_unset=True)
    if any(changes.get(f, "") is None for f in ("name", "org_type", "settings")):
        raise AppError(422, "validation_error", "Field cannot be null")
    organization = tenant.organization
    before = {k: getattr(organization, k) for k in changes}
    for key, value in changes.items():
        setattr(organization, key, value)
    audit.record(
        db,
        "organization.updated",
        "organization",
        organization.id,
        actor_id=tenant.user.id,
        organization_id=organization.id,
        before=before,
        after=changes,
    )
    db.commit()
    db.refresh(organization)
    return organization


def _list(db: Session, model, tenant: Tenant, q: str | None, active: bool | None, page: int, size: int):
    query = repo.scoped(model, tenant.id).order_by(model.name, model.id)
    if q:
        pattern = repo.contains(q)
        query = query.where(
            or_(model.name.ilike(pattern, escape="\\"), model.code.ilike(pattern, escape="\\"))
        )
    if active is not None:
        query = query.where(model.is_active.is_(active))
    items, total = repo.paginate(db, query, page, size)
    return {"items": items, "total": total, "page": page, "page_size": size}


PageNo = Query(1, ge=1, le=100_000)
PageSize = Query(20, ge=1, le=200)
Search = Query(None, max_length=100)


@router.get("/{org_id}/branches", response_model=Page[BranchOut])
def list_branches(
    q: str | None = Search,
    active: bool | None = None,
    page: int = PageNo,
    page_size: int = PageSize,
    tenant: Tenant = Depends(require("branches.read")),
    db: Session = Depends(get_db),
):
    return _list(db, Branch, tenant, q, active, page, page_size)


@router.post("/{org_id}/branches", response_model=BranchOut, status_code=201)
def create_branch(
    body: BranchCreate,
    tenant: Tenant = Depends(require("branches.manage")),
    db: Session = Depends(get_db),
):
    return service.create_unit(db, Branch, tenant.id, tenant.user.id, body.model_dump())


@router.patch("/{org_id}/branches/{branch_id}", response_model=BranchOut)
def update_branch(
    branch_id: uuid.UUID,
    body: BranchUpdate,
    tenant: Tenant = Depends(require("branches.manage")),
    db: Session = Depends(get_db),
):
    return service.update_unit(
        db, Branch, tenant.id, tenant.user.id, branch_id, body.model_dump(exclude_unset=True)
    )


@router.get("/{org_id}/departments", response_model=Page[DepartmentOut])
def list_departments(
    q: str | None = Search,
    active: bool | None = None,
    page: int = PageNo,
    page_size: int = PageSize,
    tenant: Tenant = Depends(require("departments.read")),
    db: Session = Depends(get_db),
):
    return _list(db, Department, tenant, q, active, page, page_size)


@router.post("/{org_id}/departments", response_model=DepartmentOut, status_code=201)
def create_department(
    body: DepartmentCreate,
    tenant: Tenant = Depends(require("departments.manage")),
    db: Session = Depends(get_db),
):
    return service.create_unit(db, Department, tenant.id, tenant.user.id, body.model_dump())


@router.patch("/{org_id}/departments/{department_id}", response_model=DepartmentOut)
def update_department(
    department_id: uuid.UUID,
    body: DepartmentUpdate,
    tenant: Tenant = Depends(require("departments.manage")),
    db: Session = Depends(get_db),
):
    return service.update_unit(
        db, Department, tenant.id, tenant.user.id, department_id, body.model_dump(exclude_unset=True)
    )
