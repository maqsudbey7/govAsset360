import uuid
from datetime import datetime
from typing import Literal

from pydantic import EmailStr, Field

from schemas.auth import Locale
from schemas.common import Code, Input, Name, Output

OrgType = Literal[
    "government_agency",
    "airport",
    "university",
    "hospital",
    "school",
    "municipal",
    "state_enterprise",
    "private",
]


class OrgSettings(Input):
    default_currency: str = Field(default="UZS", pattern=r"^[A-Z]{3}$")
    default_locale: Locale = "uz"
    timezone: str = Field(default="Asia/Tashkent", max_length=64)
    approval_levels: int = Field(default=1, ge=1, le=2)  # people who must approve a change


class _OrgFields(Input):
    registration_number: str | None = Field(default=None, max_length=80)
    tax_id: str | None = Field(default=None, max_length=80)
    address: str | None = Field(default=None, max_length=400)
    phone: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = None


class OrganizationCreate(_OrgFields):
    name: Name
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    org_type: OrgType
    settings: OrgSettings = Field(default_factory=OrgSettings)


class OrganizationUpdate(_OrgFields):
    name: Name | None = None
    org_type: OrgType | None = None
    settings: OrgSettings | None = None


class OrganizationOut(Output):
    id: uuid.UUID
    name: str
    slug: str
    org_type: OrgType
    registration_number: str | None
    tax_id: str | None
    address: str | None
    phone: str | None
    email: str | None
    settings: dict
    is_demo: bool
    is_active: bool
    created_at: datetime


class BranchCreate(Input):
    name: Name
    code: Code
    address: str | None = Field(default=None, max_length=400)


class BranchUpdate(Input):
    name: Name | None = None
    code: Code | None = None
    address: str | None = Field(default=None, max_length=400)
    is_active: bool | None = None


class BranchOut(Output):
    id: uuid.UUID
    name: str
    code: str
    address: str | None
    is_active: bool


class DepartmentCreate(Input):
    name: Name
    code: Code
    parent_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None


class DepartmentUpdate(Input):
    name: Name | None = None
    code: Code | None = None
    parent_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    is_active: bool | None = None


class DepartmentOut(Output):
    id: uuid.UUID
    name: str
    code: str
    parent_id: uuid.UUID | None
    branch_id: uuid.UUID | None
    is_active: bool
