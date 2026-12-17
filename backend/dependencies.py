"""Authentication and authorization dependencies. Every protected route goes through these."""

import uuid
from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from models import AuthSession, Membership, Organization, User
from permissions.catalog import PERMISSIONS
from utils import security
from utils.errors import forbidden, not_found, unauthorized

bearer = HTTPBearer(auto_error=False)


@dataclass
class Principal:
    user: User
    session_id: uuid.UUID


@dataclass
class Tenant:
    organization: Organization
    user: User
    permissions: set[str]
    department_scope: uuid.UUID | None = None  # limits a department manager to their department

    @property
    def id(self) -> uuid.UUID:
        return self.organization.id


def get_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> Principal:
    decoded = security.decode_access_token(credentials.credentials) if credentials else None
    if decoded is None:
        raise unauthorized()
    user_id, session_id = decoded
    session = db.get(AuthSession, session_id)
    user = db.get(User, user_id)
    if (
        session is None
        or user is None
        or session.user_id != user.id
        or session.revoked_at
        or session.expires_at <= security.now()
        or not user.is_active
    ):
        raise unauthorized()
    return Principal(user, session.id)


def get_active_principal(principal: Principal = Depends(get_principal)) -> Principal:
    if principal.user.must_change_password:
        raise forbidden("password_change_required", "You must change your password first")
    return principal


def get_platform_admin(principal: Principal = Depends(get_active_principal)) -> Principal:
    if not principal.user.is_platform_admin:
        raise forbidden()
    return principal


def get_tenant(
    org_id: uuid.UUID,
    principal: Principal = Depends(get_active_principal),
    db: Session = Depends(get_db),
) -> Tenant:
    """Deny by default. Non-members get 404 so other tenants' existence is not revealed."""
    organization = db.get(Organization, org_id)
    if organization is None:
        raise not_found()
    user = principal.user
    if user.is_platform_admin:
        return Tenant(organization, user, set(PERMISSIONS))
    membership = db.scalar(
        select(Membership).where(
            Membership.organization_id == org_id,
            Membership.user_id == user.id,
            Membership.is_active,
        )
    )
    if membership is None or not organization.is_active:
        raise not_found()
    scope = membership.department_id if membership.role.code == "department_manager" else None
    return Tenant(organization, user, membership.role.permission_codes, scope)


def require(permission: str):
    if permission not in PERMISSIONS:
        raise ValueError(f"unknown permission {permission}")

    def checker(tenant: Tenant = Depends(get_tenant)) -> Tenant:
        if permission not in tenant.permissions:
            raise forbidden()
        return tenant

    return checker
