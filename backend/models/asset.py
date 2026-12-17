"""Asset registry: categories, locations, employees, assets, approvals, history and files."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TenantOwned, Timestamps, UUIDPk

ASSET_STATUSES = (
    "ACTIVE",
    "IN_USE",
    "IN_STORAGE",
    "UNDER_MAINTENANCE",
    "DAMAGED",
    "MISSING",
    "TRANSFER_PENDING",
    "DISPOSED",
)
CONDITIONS = ("NEW", "GOOD", "FAIR", "POOR", "UNUSABLE")


def _same_tenant(column: str, table: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        [column, "organization_id"], [f"{table}.id", f"{table}.organization_id"]
    )


class AssetCategory(UUIDPk, Timestamps, TenantOwned, Base):
    __tablename__ = "asset_categories"
    __table_args__ = (
        UniqueConstraint("organization_id", "code"),
        UniqueConstraint("id", "organization_id"),
    )

    name: Mapped[str] = mapped_column(String(200))
    code: Mapped[str] = mapped_column(String(40))
    is_active: Mapped[bool] = mapped_column(default=True)


class Building(UUIDPk, Timestamps, TenantOwned, Base):
    __tablename__ = "buildings"
    __table_args__ = (
        UniqueConstraint("organization_id", "code"),
        UniqueConstraint("id", "organization_id"),
        _same_tenant("branch_id", "branches"),
    )

    name: Mapped[str] = mapped_column(String(200))
    code: Mapped[str] = mapped_column(String(40))
    address: Mapped[str | None] = mapped_column(String(400))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    total_area: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    branch_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    is_active: Mapped[bool] = mapped_column(default=True)


class Room(UUIDPk, Timestamps, TenantOwned, Base):
    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("building_id", "code"),
        UniqueConstraint("id", "organization_id"),
        _same_tenant("building_id", "buildings"),
    )

    building_id: Mapped[uuid.UUID] = mapped_column(index=True)
    floor: Mapped[int]
    name: Mapped[str] = mapped_column(String(200))
    code: Mapped[str] = mapped_column(String(40))  # room number
    area: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    room_type: Mapped[str | None] = mapped_column(String(80))
    plan_x: Mapped[int | None]  # position on the floor plan, 0..100
    plan_y: Mapped[int | None]
    plan_w: Mapped[int | None]
    plan_h: Mapped[int | None]
    is_active: Mapped[bool] = mapped_column(default=True)


class Employee(UUIDPk, Timestamps, TenantOwned, Base):
    """A person who can be responsible for assets. A login account is not required."""

    __tablename__ = "employees"
    __table_args__ = (
        UniqueConstraint("organization_id", "code"),
        UniqueConstraint("id", "organization_id"),
        _same_tenant("department_id", "departments"),
    )

    code: Mapped[str] = mapped_column(String(40))  # personnel number
    name: Mapped[str] = mapped_column(String(200))
    position: Mapped[str | None] = mapped_column(String(200))
    department_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    is_active: Mapped[bool] = mapped_column(default=True)


class Asset(UUIDPk, Timestamps, TenantOwned, Base):
    """Never deleted: assets are archived or recorded as disposed."""

    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("organization_id", "inventory_number"),
        UniqueConstraint("id", "organization_id"),
        _same_tenant("category_id", "asset_categories"),
        _same_tenant("department_id", "departments"),
        _same_tenant("room_id", "rooms"),
        _same_tenant("employee_id", "employees"),
        Index("ix_assets_org_status", "organization_id", "status"),
        Index("ix_assets_org_serial", "organization_id", "serial_number"),
    )

    inventory_number: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(200))
    category_id: Mapped[uuid.UUID] = mapped_column(index=True)
    description: Mapped[str | None] = mapped_column(Text)
    manufacturer: Mapped[str | None] = mapped_column(String(120))
    model: Mapped[str | None] = mapped_column(String(120))
    serial_number: Mapped[str | None] = mapped_column(String(120))
    acquisition_date: Mapped[date | None]
    acquisition_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3))
    supplier: Mapped[str | None] = mapped_column(String(200))
    warranty_until: Mapped[date | None]
    warranty_notes: Mapped[str | None] = mapped_column(String(400))
    condition: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(30))
    department_id: Mapped[uuid.UUID | None] = mapped_column(index=True)  # responsible department
    room_id: Mapped[uuid.UUID | None] = mapped_column(index=True)  # gives floor and building
    employee_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    decommission_started_at: Mapped[datetime | None]
    archived_at: Mapped[datetime | None]


class AssetRequest(UUIDPk, Timestamps, TenantOwned, Base):
    """A change that takes effect only after a second person approves it."""

    __tablename__ = "asset_requests"
    __table_args__ = (
        _same_tenant("asset_id", "assets"),
        Index(
            "uq_asset_requests_one_pending",
            "asset_id",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
    )

    asset_id: Mapped[uuid.UUID] = mapped_column(index=True)
    kind: Mapped[str] = mapped_column(String(20))
    payload: Mapped[dict] = mapped_column(JSONB)
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default="PENDING")
    previous_status: Mapped[str | None] = mapped_column(String(30))
    approvals: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None]
    decision_note: Mapped[str | None] = mapped_column(String(500))


class AssetEvent(Base):
    """Append-only lifecycle history (database triggers reject updates and deletes)."""

    __tablename__ = "asset_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    organization_id: Mapped[uuid.UUID]
    asset_id: Mapped[uuid.UUID] = mapped_column(index=True)
    kind: Mapped[str] = mapped_column(String(40))
    actor_id: Mapped[uuid.UUID | None]
    changes: Mapped[dict] = mapped_column(JSONB)  # field -> [old, new], human readable
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AssetFile(UUIDPk, Timestamps, TenantOwned, Base):
    __tablename__ = "asset_files"
    __table_args__ = (_same_tenant("asset_id", "assets"),)

    asset_id: Mapped[uuid.UUID] = mapped_column(index=True)
    kind: Mapped[str] = mapped_column(String(10))  # photo | document
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(80))
    size: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(200), unique=True)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    archived_at: Mapped[datetime | None]
