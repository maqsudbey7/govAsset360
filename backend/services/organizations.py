"""Organization, branch and department rules."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Asset, AssetCategory, Branch, Building, Department, Employee, Membership, Organization, Role, RolePermission
from permissions.catalog import DEFAULT_CATEGORIES, DEFAULT_ROLES
from repositories import tenant as repo
from services import audit
from utils.errors import AppError, conflict


def snapshot(row: object, fields: list[str]) -> dict:
    def plain(v):
        return str(v) if isinstance(v, uuid.UUID) else v

    return {f: plain(getattr(row, f)) for f in fields}


def create_default_roles(db: Session, organization_id: uuid.UUID) -> dict[str, Role]:
    roles = {}
    for code, (name, permissions) in DEFAULT_ROLES.items():
        roles[code] = Role(
            organization_id=organization_id,
            code=code,
            name=name,
            is_system=True,
            permissions=[RolePermission(permission=p) for p in permissions],
        )
        db.add(roles[code])
    return roles


def create_organization(db: Session, actor_id: uuid.UUID | None, data: dict) -> Organization:
    if db.scalar(select(Organization.id).where(Organization.slug == data["slug"])):
        raise conflict("slug_taken", "Organization slug already exists")
    organization = Organization(**data)
    db.add(organization)
    db.flush()
    create_default_roles(db, organization.id)
    db.add_all(
        AssetCategory(organization_id=organization.id, code=c, name=n) for c, n in DEFAULT_CATEGORIES
    )
    audit.record(
        db,
        "organization.created",
        "organization",
        organization.id,
        actor_id=actor_id,
        organization_id=organization.id,
        after=data,
    )
    db.commit()
    return organization


def _ensure_code_free(db: Session, model, organization_id, code: str, exclude=None) -> None:
    query = repo.scoped(model, organization_id).where(model.code == code)
    if exclude:
        query = query.where(model.id != exclude)
    if db.scalar(query):
        raise conflict("code_taken", "Code is already used in this organization")


def _check_department_links(db: Session, organization_id, data: dict, current=None) -> None:
    """Referenced rows must belong to this tenant, be active, and not form a cycle."""
    if data.get("branch_id"):
        if not repo.get_or_404(db, Branch, organization_id, data["branch_id"]).is_active:
            raise conflict("branch_archived", "Branch is archived")
    parent_id = data.get("parent_id")
    if not parent_id:
        return
    parent = repo.get_or_404(db, Department, organization_id, parent_id)
    if not parent.is_active:
        raise conflict("parent_archived", "Parent department is archived")
    seen = set()
    while parent is not None and parent.id not in seen:
        if current is not None and parent.id == current:
            raise AppError(400, "hierarchy_cycle", "A department cannot be its own ancestor")
        seen.add(parent.id)
        parent = (
            repo.get_or_404(db, Department, organization_id, parent.parent_id)
            if parent.parent_id
            else None
        )


def _ensure_archivable(db: Session, row: Branch | Department) -> None:
    org = row.organization_id
    if isinstance(row, Branch):
        used = db.scalar(
            repo.scoped(Department, org).where(Department.branch_id == row.id, Department.is_active).limit(1)
        )
    else:
        used = db.scalar(
            repo.scoped(Department, org).where(Department.parent_id == row.id, Department.is_active).limit(1)
        ) or db.scalar(
            repo.scoped(Membership, org)
            .where(Membership.department_id == row.id, Membership.is_active)
            .limit(1)
        )
    if not used:
        if isinstance(row, Branch):
            used = db.scalar(repo.scoped(Building, org).where(Building.branch_id == row.id, Building.is_active).limit(1))
        else:
            used = db.scalar(
                repo.scoped(Asset, org)
                .where(Asset.department_id == row.id, Asset.archived_at.is_(None), Asset.status != "DISPOSED")
                .limit(1)
            ) or db.scalar(
                repo.scoped(Employee, org).where(Employee.department_id == row.id, Employee.is_active).limit(1)
            )
    if used:
        raise conflict("in_use", "Cannot archive while active records still reference it")


def create_unit(db: Session, model, organization_id, actor_id, data: dict):
    kind = model.__name__.lower()
    _ensure_code_free(db, model, organization_id, data["code"])
    if model is Department:
        _check_department_links(db, organization_id, data)
    row = model(organization_id=organization_id, **data)
    db.add(row)
    db.flush()
    audit.record(
        db,
        f"{kind}.created",
        kind,
        row.id,
        actor_id=actor_id,
        organization_id=organization_id,
        after=snapshot(row, list(data)),
    )
    db.commit()
    return row


def update_unit(db: Session, model, organization_id, actor_id, entity_id, changes: dict):
    kind = model.__name__.lower()
    row = repo.get_or_404(db, model, organization_id, entity_id)
    if any(changes.get(f, "") is None for f in ("name", "code", "is_active")):
        raise AppError(422, "validation_error", "Field cannot be null")
    if "code" in changes:
        _ensure_code_free(db, model, organization_id, changes["code"], exclude=row.id)
    if model is Department:
        # Only validate links that actually change, so an edit is not blocked by history.
        links = {
            k: v for k, v in changes.items() if k in ("parent_id", "branch_id") and v != getattr(row, k)
        }
        _check_department_links(db, organization_id, links, current=row.id)
    if changes.get("is_active") is False and row.is_active:
        _ensure_archivable(db, row)
    if changes.get("is_active") is True and not row.is_active and model is Department:
        _check_department_links(
            db,
            organization_id,
            {
                "parent_id": changes.get("parent_id", row.parent_id),
                "branch_id": changes.get("branch_id", row.branch_id),
            },
            current=row.id,
        )
    before = snapshot(row, list(changes))
    for key, value in changes.items():
        setattr(row, key, value)
    audit.record(
        db,
        f"{kind}.updated",
        kind,
        row.id,
        actor_id=actor_id,
        organization_id=organization_id,
        before=before,
        after=snapshot(row, list(changes)),
    )
    db.commit()
    return row
