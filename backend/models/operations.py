"""Inventory, maintenance, warehouse, vehicles, contracts, finance and notifications."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TenantOwned, Timestamps, UUIDPk

Money = Numeric(18, 2)
Qty = Numeric(14, 3)


def _fk(column: str, table: str) -> ForeignKeyConstraint:
    """Tenant-safe reference: the target must belong to the same organization."""
    return ForeignKeyConstraint([column, "organization_id"], [f"{table}.id", f"{table}.organization_id"])


def _ids(*extra) -> tuple:
    return (UniqueConstraint("id", "organization_id"), *extra)


def _user() -> Mapped:
    return mapped_column(ForeignKey("users.id"))


class Row(UUIDPk, Timestamps, TenantOwned):
    pass


# ---------- Inventory ----------
class InventorySession(Row, Base):
    __tablename__ = "inventory_sessions"
    __table_args__ = _ids(_fk("department_id", "departments"), _fk("building_id", "buildings"))

    name: Mapped[str] = mapped_column(String(200))
    department_id: Mapped[uuid.UUID | None]
    building_id: Mapped[uuid.UUID | None]
    assigned_to: Mapped[uuid.UUID | None] = _user()
    due_date: Mapped[date | None]
    status: Mapped[str] = mapped_column(String(20), default="OPEN")  # OPEN | SUBMITTED | APPROVED
    created_by: Mapped[uuid.UUID] = _user()
    approved_by: Mapped[uuid.UUID | None] = _user()
    approved_at: Mapped[datetime | None]


class InventoryItem(Row, Base):
    __tablename__ = "inventory_items"
    __table_args__ = _ids(
        UniqueConstraint("session_id", "asset_id"),  # one verification per asset per session
        _fk("session_id", "inventory_sessions"),
        _fk("asset_id", "assets"),
        _fk("expected_room_id", "rooms"),
        _fk("actual_room_id", "rooms"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(index=True)
    asset_id: Mapped[uuid.UUID] = mapped_column(index=True)
    expected_room_id: Mapped[uuid.UUID | None]
    expected_condition: Mapped[str] = mapped_column(String(20))
    actual_room_id: Mapped[uuid.UUID | None]
    actual_condition: Mapped[str | None] = mapped_column(String(20))
    result: Mapped[str] = mapped_column(String(20), default="PENDING")  # PENDING|OK|MISPLACED|CONDITION|MISSING
    note: Mapped[str | None] = mapped_column(String(500))
    scanned_at: Mapped[datetime | None]
    scanned_by: Mapped[uuid.UUID | None] = _user()


# ---------- Maintenance ----------
class MaintenanceRequest(Row, Base):
    __tablename__ = "maintenance_requests"
    __table_args__ = _ids(_fk("asset_id", "assets"))

    asset_id: Mapped[uuid.UUID] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(10), default="MEDIUM")
    status: Mapped[str] = mapped_column(String(20), default="REPORTED", index=True)
    reported_by: Mapped[uuid.UUID] = _user()
    assignee_id: Mapped[uuid.UUID | None] = _user()
    provider: Mapped[str | None] = mapped_column(String(200))
    deadline: Mapped[date | None]
    labor_cost: Mapped[Decimal | None] = mapped_column(Money)
    service_cost: Mapped[Decimal | None] = mapped_column(Money)
    completion_note: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None]
    previous_asset_status: Mapped[str | None] = mapped_column(String(30))


class MaintenanceLog(Row, Base):
    __tablename__ = "maintenance_logs"
    __table_args__ = _ids(_fk("request_id", "maintenance_requests"))

    request_id: Mapped[uuid.UUID] = mapped_column(index=True)
    actor_id: Mapped[uuid.UUID] = _user()
    status: Mapped[str] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(String(500))


class MaintenanceSchedule(Row, Base):
    __tablename__ = "maintenance_schedules"
    __table_args__ = _ids(_fk("asset_id", "assets"), CheckConstraint("interval_days > 0", name="interval"))

    asset_id: Mapped[uuid.UUID] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(String(200))
    interval_days: Mapped[int]
    next_due: Mapped[date]
    is_active: Mapped[bool] = mapped_column(default=True)


# ---------- Warehouse ----------
class Warehouse(Row, Base):
    __tablename__ = "warehouses"
    __table_args__ = _ids(UniqueConstraint("organization_id", "code"), _fk("building_id", "buildings"))

    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(200))
    building_id: Mapped[uuid.UUID | None]
    is_active: Mapped[bool] = mapped_column(default=True)


class StockItem(Row, Base):
    __tablename__ = "stock_items"
    __table_args__ = _ids(UniqueConstraint("organization_id", "code"))

    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(200))
    group_name: Mapped[str | None] = mapped_column(String(120))
    unit: Mapped[str] = mapped_column(String(20), default="dona")
    min_level: Mapped[Decimal] = mapped_column(Qty, default=Decimal(0))
    supplier: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(default=True)


class StockBalance(Row, Base):
    __tablename__ = "stock_balances"
    __table_args__ = _ids(
        UniqueConstraint("item_id", "warehouse_id"),
        CheckConstraint("quantity >= 0", name="non_negative"),
        _fk("item_id", "stock_items"),
        _fk("warehouse_id", "warehouses"),
    )

    item_id: Mapped[uuid.UUID]
    warehouse_id: Mapped[uuid.UUID]
    quantity: Mapped[Decimal] = mapped_column(Qty, default=Decimal(0))


class StockMovement(Row, Base):
    __tablename__ = "stock_movements"
    __table_args__ = _ids(
        _fk("item_id", "stock_items"),
        _fk("warehouse_id", "warehouses"),
        _fk("maintenance_id", "maintenance_requests"),
    )

    item_id: Mapped[uuid.UUID] = mapped_column(index=True)
    warehouse_id: Mapped[uuid.UUID]
    kind: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[Decimal] = mapped_column(Qty)  # signed
    unit_cost: Mapped[Decimal | None] = mapped_column(Money)
    maintenance_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    note: Mapped[str | None] = mapped_column(String(500))
    actor_id: Mapped[uuid.UUID] = _user()


# ---------- Vehicles ----------
class Vehicle(Row, Base):
    __tablename__ = "vehicles"
    __table_args__ = _ids(
        UniqueConstraint("asset_id"),
        UniqueConstraint("organization_id", "plate"),
        _fk("asset_id", "assets"),
        _fk("driver_id", "employees"),
    )

    asset_id: Mapped[uuid.UUID]
    plate: Mapped[str] = mapped_column(String(20))
    vehicle_type: Mapped[str | None] = mapped_column(String(80))
    vin: Mapped[str | None] = mapped_column(String(40))
    driver_id: Mapped[uuid.UUID | None]
    mileage: Mapped[int | None]
    insurance_until: Mapped[date | None]
    inspection_until: Mapped[date | None]
    is_active: Mapped[bool] = mapped_column(default=True)


class FuelRecord(Row, Base):
    __tablename__ = "fuel_records"
    __table_args__ = _ids(_fk("vehicle_id", "vehicles"))

    vehicle_id: Mapped[uuid.UUID] = mapped_column(index=True)
    on_date: Mapped[date]
    litres: Mapped[Decimal] = mapped_column(Qty)
    cost: Mapped[Decimal | None] = mapped_column(Money)
    mileage: Mapped[int | None]


# ---------- Contracts, expenses, valuation ----------
class Contract(Row, Base):
    __tablename__ = "contracts"
    __table_args__ = _ids(UniqueConstraint("organization_id", "number"), _fk("asset_id", "assets"))

    number: Mapped[str] = mapped_column(String(60))
    contract_type: Mapped[str] = mapped_column(String(80))
    provider: Mapped[str] = mapped_column(String(200))
    start_date: Mapped[date]
    end_date: Mapped[date]
    amount: Mapped[Decimal | None] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3), default="UZS")
    scope: Mapped[str | None] = mapped_column(Text)
    asset_id: Mapped[uuid.UUID | None]
    status: Mapped[str] = mapped_column(String(20), default="DRAFT")  # DRAFT | APPROVED | TERMINATED
    created_by: Mapped[uuid.UUID] = _user()
    approved_by: Mapped[uuid.UUID | None] = _user()


class Expense(Row, Base):
    __tablename__ = "expenses"
    __table_args__ = _ids(
        _fk("asset_id", "assets"), _fk("contract_id", "contracts"), UniqueConstraint("maintenance_id")
    )

    asset_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    contract_id: Mapped[uuid.UUID | None]
    maintenance_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("maintenance_requests.id"))
    kind: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3), default="UZS")
    on_date: Mapped[date]
    description: Mapped[str | None] = mapped_column(String(500))
    exported_at: Mapped[datetime | None]  # sent to the accounting connector


class DepreciationRule(Row, Base):
    """Per category, chosen by the organization. No formula is assumed."""

    __tablename__ = "depreciation_rules"
    __table_args__ = _ids(UniqueConstraint("category_id"), _fk("category_id", "asset_categories"))

    category_id: Mapped[uuid.UUID]
    method: Mapped[str] = mapped_column(String(20))  # STRAIGHT_LINE | DECLINING
    useful_life_months: Mapped[int]
    residual_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal(0))
    annual_rate_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))


class Valuation(Row, Base):
    __tablename__ = "valuations"
    __table_args__ = _ids(_fk("asset_id", "assets"))

    asset_id: Mapped[uuid.UUID] = mapped_column(index=True)
    on_date: Mapped[date]
    value: Mapped[Decimal] = mapped_column(Money)
    reason: Mapped[str] = mapped_column(String(500))
    actor_id: Mapped[uuid.UUID] = _user()


# ---------- Attachments and notifications ----------
class Attachment(Row, Base):
    """Files for buildings, contracts, maintenance work (before/after) and inventory evidence."""

    __tablename__ = "attachments"
    __table_args__ = _ids()

    entity_type: Mapped[str] = mapped_column(String(20))
    entity_id: Mapped[uuid.UUID] = mapped_column(index=True)
    label: Mapped[str | None] = mapped_column(String(20))
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(80))
    size: Mapped[int]
    storage_key: Mapped[str] = mapped_column(String(200), unique=True)
    uploaded_by: Mapped[uuid.UUID] = _user()


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("organization_id", "user_id", "dedupe_key"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    link: Mapped[str] = mapped_column(String(200))
    dedupe_key: Mapped[str] = mapped_column(String(120))
    read_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
