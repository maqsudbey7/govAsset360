"""Live asset aggregates. Values are totalled per currency; currencies are never mixed."""

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import (
    Asset,
    AssetCategory,
    AssetRequest,
    Building,
    Department,
    Expense,
    InventoryItem,
    MaintenanceRequest,
    Room,
)


def asset_stats(db: Session, organization_id, department_id=None, acquired_from=None, acquired_to=None) -> dict:
    conditions = [
        Asset.organization_id == organization_id,
        Asset.archived_at.is_(None),
        Asset.status != "DISPOSED",
    ]
    if department_id:
        conditions.append(Asset.department_id == department_id)
    if acquired_from:
        conditions.append(Asset.acquisition_date >= acquired_from)
    if acquired_to:
        conditions.append(Asset.acquisition_date <= acquired_to)

    def count(*extra) -> int:
        return db.scalar(select(func.count()).select_from(Asset).where(*conditions, *extra)) or 0

    def grouped(key, label, *joins) -> list[dict]:
        query = select(key, label, func.count(Asset.id)).select_from(Asset)
        for target, on in joins:
            query = query.join(target, on)
        query = query.where(*conditions).group_by(key, label).order_by(func.count(Asset.id).desc()).limit(12)
        return [{"key": str(k), "label": str(n), "count": v} for k, n, v in db.execute(query)]

    values = db.execute(
        select(Asset.currency, func.sum(Asset.acquisition_value))
        .where(*conditions, Asset.acquisition_value.is_not(None))
        .group_by(Asset.currency)
        .order_by(Asset.currency)
    )
    today = date.today()
    return {
        "total": count(),
        "values": [{"currency": c, "total": str(t)} for c, t in values],
        "without_responsible": count(Asset.employee_id.is_(None)),
        "warranty_expiring": count(Asset.warranty_until.between(today, today + timedelta(days=90))),
        "pending_requests": db.scalar(
            select(func.count())
            .select_from(AssetRequest)
            .where(AssetRequest.organization_id == organization_id, AssetRequest.status == "PENDING")
        ),
        "by_category": grouped(
            AssetCategory.code, AssetCategory.name, (AssetCategory, AssetCategory.id == Asset.category_id)
        ),
        "by_status": grouped(Asset.status, Asset.status),
        "by_condition": grouped(Asset.condition, Asset.condition),
        "by_department": grouped(
            Department.code, Department.name, (Department, Department.id == Asset.department_id)
        ),
        "by_building": grouped(
            Building.code,
            Building.name,
            (Room, Room.id == Asset.room_id),
            (Building, Building.id == Room.building_id),
        ),
    }


def operation_stats(db: Session, tenant) -> dict:
    """Only figures the caller may see; anything else is null."""
    org, have, today = tenant.id, tenant.permissions, date.today()

    def count(model, *conditions) -> int:
        return db.scalar(select(func.count()).select_from(model).where(model.organization_id == org, *conditions)) or 0

    live = (Asset.archived_at.is_(None), Asset.status != "DISPOSED")
    stats = dict.fromkeys(
        ("open_maintenance", "overdue_maintenance", "utilization_percent", "not_verified",
         "inventory_completion_percent", "expenses"))
    if "maintenance.read" in have:
        is_open = MaintenanceRequest.status.not_in(("VERIFIED", "REJECTED"))
        stats["open_maintenance"] = count(MaintenanceRequest, is_open)
        stats["overdue_maintenance"] = count(MaintenanceRequest, is_open, MaintenanceRequest.deadline < today)
    if "assets.read" in have:
        total = count(Asset, *live)
        # Utilization: share of live assets whose status is IN_USE.
        stats["utilization_percent"] = round(100 * count(Asset, *live, Asset.status == "IN_USE") / total) if total else None
    if "inventory.read" in have:
        verified = select(InventoryItem.asset_id).where(
            InventoryItem.organization_id == org, InventoryItem.result.in_(("OK", "MISPLACED", "CONDITION")),
            InventoryItem.scanned_at >= today - timedelta(days=365))
        stats["not_verified"] = count(Asset, *live, Asset.id.not_in(verified))
        items = count(InventoryItem)
        done = count(InventoryItem, InventoryItem.result != "PENDING")
        stats["inventory_completion_percent"] = round(100 * done / items) if items else None
    if "expenses.read" in have:
        rows = db.execute(select(Expense.currency, func.sum(Expense.amount))
                          .where(Expense.organization_id == org).group_by(Expense.currency))
        stats["expenses"] = [{"currency": c, "total": str(t)} for c, t in rows]
    return stats
