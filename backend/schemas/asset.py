import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field

from schemas.common import Code, Input, Name, Output

Status = Literal[
    "ACTIVE", "IN_USE", "IN_STORAGE", "UNDER_MAINTENANCE", "DAMAGED", "MISSING", "TRANSFER_PENDING", "DISPOSED"
]
Condition = Literal["NEW", "GOOD", "FAIR", "POOR", "UNUSABLE"]
RequestKind = Literal["assign", "unassign", "transfer", "relocate", "status", "decommission", "dispose"]


class CategoryCreate(Input):
    name: Name
    code: Code


class CategoryUpdate(Input):
    name: Name | None = None
    code: Code | None = None
    is_active: bool | None = None


class CategoryOut(Output):
    id: uuid.UUID
    name: str
    code: str
    is_active: bool


class BuildingCreate(Input):
    name: Name
    code: Code
    address: str | None = Field(default=None, max_length=400)
    branch_id: uuid.UUID | None = None
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    total_area: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)


class BuildingUpdate(Input):
    name: Name | None = None
    code: Code | None = None
    address: str | None = Field(default=None, max_length=400)
    branch_id: uuid.UUID | None = None
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    total_area: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    is_active: bool | None = None


class BuildingOut(Output):
    id: uuid.UUID
    name: str
    code: str
    address: str | None
    branch_id: uuid.UUID | None
    latitude: Decimal | None
    longitude: Decimal | None
    total_area: Decimal | None
    is_active: bool


class RoomCreate(Input):
    building_id: uuid.UUID
    floor: int = Field(ge=-5, le=150)
    name: str = Field(min_length=1, max_length=200)
    code: Code
    area: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    room_type: str | None = Field(default=None, max_length=80)


class RoomUpdate(Input):
    floor: int | None = Field(default=None, ge=-5, le=150)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: Code | None = None
    area: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    room_type: str | None = Field(default=None, max_length=80)
    is_active: bool | None = None


class RoomOut(Output):
    id: uuid.UUID
    building_id: uuid.UUID
    floor: int
    name: str
    code: str
    area: Decimal | None
    room_type: str | None
    is_active: bool


class EmployeeCreate(Input):
    code: Code
    name: Name
    position: str | None = Field(default=None, max_length=200)
    department_id: uuid.UUID | None = None


class EmployeeUpdate(Input):
    code: Code | None = None
    name: Name | None = None
    position: str | None = Field(default=None, max_length=200)
    department_id: uuid.UUID | None = None
    is_active: bool | None = None


class EmployeeOut(Output):
    id: uuid.UUID
    code: str
    name: str
    position: str | None
    department_id: uuid.UUID | None
    is_active: bool


class _AssetDetails(Input):
    """Descriptive fields that may be edited directly."""

    description: str | None = Field(default=None, max_length=4000)
    manufacturer: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=120)
    serial_number: str | None = Field(default=None, max_length=120)
    acquisition_date: date | None = None
    acquisition_value: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    supplier: str | None = Field(default=None, max_length=200)
    warranty_until: date | None = None
    warranty_notes: str | None = Field(default=None, max_length=400)
    notes: str | None = Field(default=None, max_length=4000)


class AssetCreate(_AssetDetails):
    """Registration. Assigning a person is a separate, approved request."""

    inventory_number: Code
    name: Name
    category_id: uuid.UUID
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    condition: Condition = "GOOD"
    status: Literal["ACTIVE", "IN_STORAGE"] = "IN_STORAGE"
    department_id: uuid.UUID | None = None
    room_id: uuid.UUID | None = None
    allow_duplicate_serial: bool = False


class AssetUpdate(_AssetDetails):
    """Location, responsibility and status are deliberately absent: they need approval."""

    inventory_number: Code | None = None
    name: Name | None = None
    category_id: uuid.UUID | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    condition: Condition | None = None
    allow_duplicate_serial: bool = False


class AssetOut(Output):
    id: uuid.UUID
    inventory_number: str
    name: str
    category_id: uuid.UUID
    category_name: str
    description: str | None
    manufacturer: str | None
    model: str | None
    serial_number: str | None
    acquisition_date: date | None
    acquisition_value: Decimal | None
    currency: str
    supplier: str | None
    warranty_until: date | None
    warranty_notes: str | None
    condition: Condition
    status: Status
    department_id: uuid.UUID | None
    department_name: str | None
    building_id: uuid.UUID | None
    building_name: str | None
    floor: int | None
    room_id: uuid.UUID | None
    room_name: str | None
    employee_id: uuid.UUID | None
    employee_name: str | None
    notes: str | None
    decommission_started_at: datetime | None
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ArchiveIn(Input):
    reason: str = Field(min_length=3, max_length=500)


class RequestCreate(Input):
    kind: RequestKind
    reason: str = Field(min_length=3, max_length=500)
    employee_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    room_id: uuid.UUID | None = None
    status: Literal["ACTIVE", "IN_USE", "IN_STORAGE", "UNDER_MAINTENANCE", "DAMAGED", "MISSING"] | None = None


class DecisionIn(Input):
    approve: bool
    note: str | None = Field(default=None, max_length=500)


class RequestOut(Output):
    id: uuid.UUID
    asset_id: uuid.UUID
    asset_name: str
    inventory_number: str
    kind: RequestKind
    target: str | None  # human readable
    reason: str
    status: Literal["PENDING", "APPROVED", "REJECTED", "CANCELLED"]
    approvals_done: int = 0
    approvals_needed: int = 1
    requested_by: uuid.UUID
    requested_by_name: str
    decided_by_name: str | None
    decision_note: str | None
    created_at: datetime
    decided_at: datetime | None


class EventOut(Output):
    id: int
    kind: str
    actor_name: str | None
    changes: dict
    note: str | None
    created_at: datetime


class FileOut(Output):
    id: uuid.UUID
    kind: Literal["photo", "document"]
    filename: str
    content_type: str
    size: int
    created_at: datetime


class ImportError_(Output):
    row: int
    field: str
    code: str


class ImportOut(Output):
    rows: int
    created: int
    dry_run: bool
    errors: list[ImportError_]
