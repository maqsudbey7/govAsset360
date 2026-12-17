"""Schemas for inventory, maintenance, warehouse, vehicles, contracts and finance."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, create_model

from schemas.common import Code, Input, Name, Output
from schemas.asset import Condition

Money = Field(None, ge=0, max_digits=18, decimal_places=2)
Priority = Literal["LOW", "MEDIUM", "HIGH", "URGENT"]
Currency = Field(default="UZS", pattern=r"^[A-Z]{3}$")


def pair(name: str, fields: dict):
    """Builds Create (as declared), Update (all optional) and Out (all fields + id) schemas."""
    create = create_model(f"{name}Create", __base__=Input, **fields)
    update = create_model(
        f"{name}Update",
        __base__=Input,
        **{
            key: (Annotated[(f.annotation | None, *f.metadata)] if f.metadata else f.annotation | None, None)
            for key, f in create.model_fields.items()
        },
    )
    out = create_model(
        f"{name}Out",
        __base__=Output,
        id=(uuid.UUID, ...),
        **{key: (f.annotation | None, None) for key, f in create.model_fields.items()},
    )
    return create, update, out


def text(limit: int = 200, required: bool = False):
    return (str, Field(min_length=1, max_length=limit)) if required else (str | None, Field(None, max_length=limit))


ref = (uuid.UUID | None, None)
opt_date = (date | None, None)
opt_money = (Decimal | None, Field(None, ge=0, max_digits=18, decimal_places=2))
active = (bool, True)

Schedule = pair("Schedule", {
    "asset_id": (uuid.UUID, ...), "title": text(200, True), "interval_days": (int, Field(ge=1, le=3650)),
    "next_due": (date, ...), "is_active": active,
})
Warehouse = pair("Warehouse", {"code": (Code, ...), "name": (Name, ...), "building_id": ref, "is_active": active})
StockItem = pair("StockItem", {
    "code": (Code, ...), "name": (Name, ...), "group_name": text(120), "unit": (str, Field("dona", max_length=20)),
    "min_level": (Decimal, Field(Decimal(0), ge=0, max_digits=14, decimal_places=3)), "supplier": text(),
    "is_active": active,
})
Vehicle = pair("Vehicle", {
    "asset_id": (uuid.UUID, ...), "plate": text(20, True), "vehicle_type": text(80), "vin": text(40),
    "driver_id": ref, "mileage": (int | None, Field(None, ge=0)), "insurance_until": opt_date,
    "inspection_until": opt_date, "is_active": active,
})
Fuel = pair("Fuel", {
    "vehicle_id": (uuid.UUID, ...), "on_date": (date, ...),
    "litres": (Decimal, Field(gt=0, max_digits=14, decimal_places=3)), "cost": opt_money,
    "mileage": (int | None, Field(None, ge=0)),
})
Contract = pair("Contract", {
    "number": text(60, True), "contract_type": text(80, True), "provider": text(200, True),
    "start_date": (date, ...), "end_date": (date, ...), "amount": opt_money, "currency": (str, Currency),
    "scope": text(4000), "asset_id": ref,
})
Expense = pair("Expense", {
    "kind": (Literal["REPAIR", "MAINTENANCE", "SPARE_PARTS", "SERVICE", "INSURANCE", "OTHER"], ...),
    "amount": (Decimal, Field(gt=0, max_digits=18, decimal_places=2)), "currency": (str, Currency),
    "on_date": (date, ...), "asset_id": ref, "contract_id": ref, "description": text(500),
})
Depreciation = pair("Depreciation", {
    "category_id": (uuid.UUID, ...), "method": (Literal["STRAIGHT_LINE", "DECLINING"], ...),
    "useful_life_months": (int, Field(ge=1, le=1200)),
    "residual_percent": (Decimal, Field(Decimal(0), ge=0, le=100, max_digits=5, decimal_places=2)),
    "annual_rate_percent": (Decimal | None, Field(None, ge=0, le=100, max_digits=5, decimal_places=2)),
})


class SessionCreate(Input):
    name: Name
    department_id: uuid.UUID | None = None
    building_id: uuid.UUID | None = None
    assigned_to: uuid.UUID | None = None
    due_date: date | None = None


class ScanIn(Input):
    code: str = Field(min_length=1, max_length=100)
    actual_room_id: uuid.UUID | None = None
    actual_condition: Condition | None = None
    missing: bool = False
    note: str | None = Field(default=None, max_length=500)
    scanned_at: datetime | None = None
    overwrite: bool = False


class FaultIn(Input):
    asset_id: uuid.UUID
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    priority: Priority = "MEDIUM"
    deadline: date | None = None


class MoveIn(Input):
    status: Literal["APPROVED", "ASSIGNED", "IN_PROGRESS", "WAITING_FOR_PARTS", "COMPLETED", "VERIFIED", "REJECTED"]
    note: str | None = Field(default=None, max_length=500)
    assignee_id: uuid.UUID | None = None
    deadline: date | None = None
    provider: str | None = Field(default=None, max_length=200)
    labor_cost: Decimal | None = Money
    service_cost: Decimal | None = Money
    completion_note: str | None = Field(default=None, max_length=4000)


class StockMoveIn(Input):
    kind: Literal["RECEIPT", "ISSUE", "TRANSFER", "ADJUSTMENT"]
    item_id: uuid.UUID
    warehouse_id: uuid.UUID
    target_warehouse_id: uuid.UUID | None = None
    quantity: Decimal = Field(max_digits=14, decimal_places=3)
    unit_cost: Decimal | None = Money
    maintenance_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=500)


class ValuationIn(Input):
    on_date: date
    value: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    reason: str = Field(min_length=3, max_length=500)
