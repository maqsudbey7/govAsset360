"""Members, roles and dashboard schemas."""

import uuid

from pydantic import EmailStr, Field

from schemas.common import Input, Name, NewPassword, Output


class MemberCreate(Input):
    email: EmailStr
    full_name: Name
    password: NewPassword  # temporary: the user must change it at first sign-in
    role_id: uuid.UUID
    department_id: uuid.UUID | None = None


class MemberUpdate(Input):
    role_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    is_active: bool | None = None


class MemberOut(Output):
    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str
    role_id: uuid.UUID
    role_code: str
    role_name: str
    department_id: uuid.UUID | None
    is_active: bool


class RoleCreate(Input):
    code: str = Field(min_length=2, max_length=60, pattern=r"^[a-z][a-z0-9_]*$")
    name: str = Field(min_length=2, max_length=120)
    permissions: list[str] = Field(default_factory=list, max_length=200)


class RoleUpdate(Input):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    permissions: list[str] | None = Field(default=None, max_length=200)


class RoleOut(Output):
    id: uuid.UUID
    code: str
    name: str
    is_system: bool
    locked: bool
    permissions: list[str]
    member_count: int


class CountItem(Output):
    key: str
    label: str
    count: int


class ValueTotal(Output):
    currency: str
    total: str


class AssetStats(Output):
    total: int
    values: list[ValueTotal]
    without_responsible: int
    warranty_expiring: int
    pending_requests: int
    by_category: list[CountItem]
    by_status: list[CountItem]
    by_condition: list[CountItem]
    by_department: list[CountItem]
    by_building: list[CountItem]


class OperationStats(Output):
    open_maintenance: int | None
    overdue_maintenance: int | None
    utilization_percent: int | None
    not_verified: int | None
    inventory_completion_percent: int | None
    expenses: list[ValueTotal] | None


class DashboardOut(Output):
    operations: OperationStats
    assets: AssetStats | None
    departments: int
    branches: int
    active_members: int
    inactive_members: int
    members_without_department: int
    members_by_role: list[CountItem]
    members_by_department: list[CountItem]
