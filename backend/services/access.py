"""Members and roles, including the anti-privilege-escalation rules.

1. Nobody can grant a permission they do not hold (directly or through a role assignment).
2. Nobody can modify a member or role that holds permissions they lack.
3. Nobody can change their own membership.
4. An organization always keeps at least one active administrator.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dependencies import Tenant
from models import Department, Membership, Role, RolePermission, User
from permissions.catalog import ADMIN_ROLE, PERMISSIONS
from repositories import tenant as repo
from services import audit
from utils import security
from utils.errors import AppError, conflict, forbidden


def _ensure_holds(tenant: Tenant, permissions: set[str]) -> None:
    if not permissions <= tenant.permissions:
        raise forbidden("privilege_escalation", "You cannot grant or manage permissions you lack")


def _check_department(db: Session, organization_id, department_id) -> None:
    if department_id and not repo.get_or_404(db, Department, organization_id, department_id).is_active:
        raise conflict("department_archived", "Department is archived")


def add_member(db: Session, tenant: Tenant, data: dict) -> Membership:
    role = repo.get_or_404(db, Role, tenant.id, data["role_id"])
    _ensure_holds(tenant, role.permission_codes)
    _check_department(db, tenant.id, data.get("department_id"))
    email = data["email"].lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(
            email=email,
            full_name=data["full_name"],
            password_hash=security.hash_password(data["password"]),
            locale=tenant.organization.settings.get("default_locale", "uz"),
            must_change_password=True,
        )
        db.add(user)
        db.flush()
    elif not tenant.user.is_platform_admin:
        # An organization must not be able to attach (or learn about) another tenant's account.
        raise conflict("email_unavailable", "This email cannot be added. Contact the platform administrator")
    elif db.scalar(repo.scoped(Membership, tenant.id).where(Membership.user_id == user.id)):
        raise conflict("already_member", "User is already a member")

    membership = Membership(
        organization_id=tenant.id,
        user_id=user.id,
        role_id=role.id,
        department_id=data.get("department_id"),
    )
    db.add(membership)
    db.flush()
    audit.record(
        db,
        "member.added",
        "membership",
        membership.id,
        actor_id=tenant.user.id,
        organization_id=tenant.id,
        after={"email": email, "role": role.code},
    )
    db.commit()
    db.refresh(membership)
    return membership


def update_member(db: Session, tenant: Tenant, membership_id: uuid.UUID, changes: dict) -> Membership:
    membership = repo.get_or_404(db, Membership, tenant.id, membership_id)
    if membership.user_id == tenant.user.id:
        raise forbidden("cannot_modify_self", "You cannot change your own membership")
    _ensure_holds(tenant, membership.role.permission_codes)
    if any(changes.get(f, "") is None for f in ("role_id", "is_active")):
        raise AppError(422, "validation_error", "Field cannot be null")

    new_role = membership.role
    if "role_id" in changes:
        new_role = repo.get_or_404(db, Role, tenant.id, changes["role_id"])
        _ensure_holds(tenant, new_role.permission_codes)
    if changes.get("department_id") and changes["department_id"] != membership.department_id:
        _check_department(db, tenant.id, changes["department_id"])

    loses_admin = membership.role.code == ADMIN_ROLE and (
        new_role.code != ADMIN_ROLE or changes.get("is_active") is False
    )
    if loses_admin and membership.is_active:
        # Lock all admin rows so two concurrent demotions cannot remove the last two admins.
        admins = db.scalars(
            select(Membership.id)
            .where(
                Membership.organization_id == tenant.id,
                Membership.role_id == membership.role_id,
                Membership.is_active,
            )
            .with_for_update()
        ).all()
        if len(admins) <= 1:
            raise conflict("last_admin", "The organization must keep an active administrator")

    def state() -> dict:
        return {
            "role_id": str(membership.role_id),
            "department_id": str(membership.department_id) if membership.department_id else None,
            "is_active": membership.is_active,
        }

    before = state()
    for key, value in changes.items():
        setattr(membership, key, value)
    audit.record(
        db,
        "member.updated",
        "membership",
        membership.id,
        actor_id=tenant.user.id,
        organization_id=tenant.id,
        before=before,
        after=state(),
    )
    db.commit()
    db.refresh(membership)
    return membership


def _validate_permissions(tenant: Tenant, permissions: list[str]) -> set[str]:
    codes = set(permissions)
    if codes - set(PERMISSIONS):
        raise AppError(422, "unknown_permission", "Unknown permission code")
    _ensure_holds(tenant, codes)
    return codes


def member_counts(db: Session, organization_id) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(Membership.role_id, func.count())
        .where(Membership.organization_id == organization_id)
        .group_by(Membership.role_id)
    )
    return dict(rows.all())


def create_role(db: Session, tenant: Tenant, data: dict) -> Role:
    codes = _validate_permissions(tenant, data["permissions"])
    if db.scalar(repo.scoped(Role, tenant.id).where(Role.code == data["code"])):
        raise conflict("code_taken", "Role code already exists")
    role = Role(
        organization_id=tenant.id,
        code=data["code"],
        name=data["name"],
        permissions=[RolePermission(permission=p) for p in sorted(codes)],
    )
    db.add(role)
    db.flush()
    audit.record(
        db,
        "role.created",
        "role",
        role.id,
        actor_id=tenant.user.id,
        organization_id=tenant.id,
        after={"code": role.code, "permissions": sorted(codes)},
    )
    db.commit()
    return role


def update_role(db: Session, tenant: Tenant, role_id: uuid.UUID, changes: dict) -> Role:
    role = repo.get_or_404(db, Role, tenant.id, role_id)
    if role.code == ADMIN_ROLE:
        raise forbidden("role_locked", "The administrator role cannot be changed")
    _ensure_holds(tenant, role.permission_codes)
    before = {"name": role.name, "permissions": sorted(role.permission_codes)}
    if changes.get("name"):
        role.name = changes["name"]
    if changes.get("permissions") is not None:
        codes = _validate_permissions(tenant, changes["permissions"])
        existing = {p.permission: p for p in role.permissions}
        role.permissions = [existing.get(c) or RolePermission(permission=c) for c in sorted(codes)]
    audit.record(
        db,
        "role.updated",
        "role",
        role.id,
        actor_id=tenant.user.id,
        organization_id=tenant.id,
        before=before,
        after={"name": role.name, "permissions": sorted(role.permission_codes)},
    )
    db.commit()
    return role


def delete_role(db: Session, tenant: Tenant, role_id: uuid.UUID) -> None:
    role = repo.get_or_404(db, Role, tenant.id, role_id)
    if role.is_system:
        raise forbidden("role_locked", "Built-in roles cannot be deleted")
    _ensure_holds(tenant, role.permission_codes)
    if member_counts(db, tenant.id).get(role.id):
        raise conflict("in_use", "Role is assigned to members")
    audit.record(
        db,
        "role.deleted",
        "role",
        role.id,
        actor_id=tenant.user.id,
        organization_id=tenant.id,
        before={"code": role.code, "permissions": sorted(role.permission_codes)},
    )
    db.delete(role)
    db.commit()
