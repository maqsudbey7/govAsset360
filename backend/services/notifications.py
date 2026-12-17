"""In-app notifications. Text is rendered by the client from `kind` and `params`."""

import asyncio
import logging
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from database import SessionLocal
from models import (
    Asset,
    Contract,
    InventorySession,
    MaintenanceSchedule,
    Membership,
    Notification,
    Organization,
    RolePermission,
    StockBalance,
    StockItem,
    Vehicle,
)

log = logging.getLogger("govasset.notifications")


def recipients(db: Session, organization_id, permission: str) -> list:
    return list(
        db.scalars(
            select(Membership.user_id)
            .join(RolePermission, RolePermission.role_id == Membership.role_id)
            .where(
                Membership.organization_id == organization_id,
                Membership.is_active,
                RolePermission.permission == permission,
            )
        )
    )


def notify(db: Session, organization_id, users, kind: str, params: dict, link: str, key: str) -> None:
    """Idempotent: the same event never notifies a user twice. Honors muted kinds."""
    from models import User

    users = {u for u in users if u}
    if not users:
        return
    muted = {
        uid for uid, kinds in db.execute(select(User.id, User.muted_notifications).where(User.id.in_(users)))
        if kind in (kinds or [])
    }
    rows = [
        dict(organization_id=organization_id, user_id=u, kind=kind, params=params, link=link, dedupe_key=key)
        for u in users - muted
    ]
    if rows:
        db.execute(insert(Notification).on_conflict_do_nothing(), rows)


def refresh_reminders(db: Session, organization_id) -> None:
    """Creates due reminders. Runs periodically and is safe to repeat."""
    today, soon = date.today(), date.today() + timedelta(days=30)
    managers = recipients(db, organization_id, "maintenance.manage")
    for s in db.scalars(
        select(MaintenanceSchedule).where(
            MaintenanceSchedule.organization_id == organization_id,
            MaintenanceSchedule.is_active,
            MaintenanceSchedule.next_due <= today + timedelta(days=7),
        )
    ):
        notify(db, organization_id, managers, "maintenance_due", {"title": s.title, "date": str(s.next_due)},
               "/maintenance/schedules", f"schedule:{s.id}:{s.next_due}")

    asset_managers = recipients(db, organization_id, "assets.manage")
    expiring = db.scalar(
        select(func.count()).select_from(Asset).where(
            Asset.organization_id == organization_id, Asset.archived_at.is_(None),
            Asset.warranty_until.between(today, soon),
        )
    )
    if expiring:
        notify(db, organization_id, asset_managers, "warranty", {"count": expiring}, "/assets",
               f"warranty:{today:%Y-%m}")

    contract_managers = recipients(db, organization_id, "contracts.manage")
    for c in db.scalars(
        select(Contract).where(
            Contract.organization_id == organization_id, Contract.status == "APPROVED",
            Contract.end_date.between(today, soon),
        )
    ):
        notify(db, organization_id, contract_managers, "contract_ending",
               {"title": c.number, "date": str(c.end_date)}, "/contracts", f"contract:{c.id}")

    fleet = recipients(db, organization_id, "vehicles.manage")
    for v in db.scalars(select(Vehicle).where(Vehicle.organization_id == organization_id, Vehicle.is_active)):
        for field, until in (("insurance", v.insurance_until), ("inspection", v.inspection_until)):
            if until and until <= soon:
                notify(db, organization_id, fleet, f"vehicle_{field}", {"title": v.plate, "date": str(until)},
                       "/vehicles", f"vehicle:{v.id}:{field}:{until}")

    inventory = recipients(db, organization_id, "inventory.manage")
    for s in db.scalars(
        select(InventorySession).where(
            InventorySession.organization_id == organization_id, InventorySession.status == "OPEN",
            InventorySession.due_date < today,
        )
    ):
        notify(db, organization_id, [*inventory, s.assigned_to], "inventory_overdue",
               {"title": s.name, "date": str(s.due_date)}, f"/inventory/{s.id}", f"overdue:{s.id}")

    stock = recipients(db, organization_id, "warehouse.manage")
    totals = (
        select(StockBalance.item_id, func.sum(StockBalance.quantity).label("total"))
        .where(StockBalance.organization_id == organization_id)
        .group_by(StockBalance.item_id)
        .subquery()
    )
    low = db.execute(
        select(StockItem.id, StockItem.name, func.coalesce(totals.c.total, 0))
        .outerjoin(totals, totals.c.item_id == StockItem.id)
        .where(
            StockItem.organization_id == organization_id, StockItem.is_active,
            func.coalesce(totals.c.total, 0) < StockItem.min_level,
        )
    )
    for item_id, name, total in low:
        notify(db, organization_id, stock, "low_stock", {"title": name, "count": float(total)},
               "/warehouse", f"low:{item_id}:{today:%Y-%W}")


def refresh_all() -> None:
    with SessionLocal() as db:
        for org_id in db.scalars(select(Organization.id).where(Organization.is_active)).all():
            refresh_reminders(db, org_id)
        db.commit()


async def reminder_loop(interval: int = 900) -> None:
    while True:
        try:
            await asyncio.to_thread(refresh_all)
        except Exception:
            log.exception("Reminder refresh failed")
        await asyncio.sleep(interval)
