"""Maintenance workflow, preventive schedules and warehouse stock movements."""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from dependencies import Tenant
from models import (
    Asset,
    Expense,
    MaintenanceLog,
    MaintenanceRequest,
    MaintenanceSchedule,
    Membership,
    StockBalance,
    StockItem,
    StockMovement,
    Warehouse,
)
from repositories import tenant as repo
from services import assets, audit, notifications
from utils import security
from utils.errors import AppError, conflict, forbidden

# current -> {next status: permission required}
TRANSITIONS = {
    "REPORTED": {"APPROVED": "maintenance.manage", "REJECTED": "maintenance.manage"},
    "APPROVED": {"ASSIGNED": "maintenance.manage", "REJECTED": "maintenance.manage"},
    "ASSIGNED": {"IN_PROGRESS": "maintenance.report"},
    "IN_PROGRESS": {"WAITING_FOR_PARTS": "maintenance.report", "COMPLETED": "maintenance.report"},
    "WAITING_FOR_PARTS": {"IN_PROGRESS": "maintenance.report"},
    "COMPLETED": {"VERIFIED": "maintenance.verify", "IN_PROGRESS": "maintenance.verify"},
}
OPEN_STATUSES = ("REPORTED", "APPROVED", "ASSIGNED", "IN_PROGRESS", "WAITING_FOR_PARTS", "COMPLETED")


def _log(db, tenant, request, note=None):
    db.add(MaintenanceLog(organization_id=tenant.id, request_id=request.id, actor_id=tenant.user.id,
                          status=request.status, note=note))
    audit.record(db, f"maintenance.{request.status.lower()}", "maintenance_request", request.id,
                 actor_id=tenant.user.id, organization_id=tenant.id)


def report(db: Session, tenant: Tenant, data: dict, *, commit: bool = True) -> MaintenanceRequest:
    asset = repo.get_or_404(db, Asset, tenant.id, data["asset_id"])
    if asset.archived_at or asset.status == "DISPOSED":
        raise conflict("asset_closed", "Archived or disposed assets cannot be serviced")
    request = MaintenanceRequest(organization_id=tenant.id, reported_by=tenant.user.id, status="REPORTED", **data)
    db.add(request)
    db.flush()
    _log(db, tenant, request)
    assets.record_event(db, asset, "fault_reported", tenant.user.id, {}, request.title)
    notifications.notify(db, tenant.id, notifications.recipients(db, tenant.id, "maintenance.manage"),
                         "fault_reported", {"title": request.title}, f"/maintenance/{request.id}",
                         f"fault:{request.id}")
    if commit:
        db.commit()
    return request


def move(db: Session, tenant: Tenant, request_id, status: str, data: dict, *, commit=True) -> MaintenanceRequest:
    request = repo.get_or_404(db, MaintenanceRequest, tenant.id, request_id)
    db.refresh(request, with_for_update=True)
    needed = TRANSITIONS.get(request.status, {}).get(status)
    if needed is None:
        raise conflict("invalid_transition", f"Cannot move from {request.status} to {status}")
    if needed not in tenant.permissions:
        raise forbidden()
    asset = assets.lock(db, tenant.id, request.asset_id)

    if status == "ASSIGNED":
        assignee = data.get("assignee_id")
        if not assignee or not db.scalar(
            repo.scoped(Membership, tenant.id).where(Membership.user_id == assignee, Membership.is_active)
        ):
            raise AppError(422, "assignee_required", "Choose an active member as technician")
        request.assignee_id = assignee
        notifications.notify(db, tenant.id, [assignee], "work_assigned", {"title": request.title},
                             f"/maintenance/{request.id}", f"work:{request.id}")
    for field in ("deadline", "provider", "labor_cost", "service_cost", "completion_note"):
        if data.get(field) is not None:
            setattr(request, field, data[field])

    if status == "IN_PROGRESS" and request.previous_asset_status is None:
        request.previous_asset_status = asset.status
        if asset.status not in ("TRANSFER_PENDING", "UNDER_MAINTENANCE"):
            assets.record_event(db, asset, "status", tenant.user.id,
                                {"status": [asset.status, "UNDER_MAINTENANCE"]}, request.title)
            asset.status = "UNDER_MAINTENANCE"
    if status == "COMPLETED":
        request.completed_at = security.now()
    if status == "VERIFIED":
        if request.assignee_id == tenant.user.id:
            raise forbidden("self_approval", "Completed work must be verified by another person")
        previous = request.previous_asset_status
        if asset.status == "UNDER_MAINTENANCE" and previous:
            restored = "IN_USE" if asset.employee_id else "IN_STORAGE"
            assets.record_event(db, asset, "status", tenant.user.id, {"status": [asset.status, restored]},
                                request.title)
            asset.status = restored
        _book_expense(db, tenant, request)

    request.status = status
    _log(db, tenant, request, data.get("note"))
    if status == "COMPLETED":
        notifications.notify(db, tenant.id, notifications.recipients(db, tenant.id, "maintenance.verify"),
                             "work_completed", {"title": request.title}, f"/maintenance/{request.id}",
                             f"done:{request.id}:{security.now().timestamp()}")
    if commit:
        db.commit()
    return request


def parts_cost(db: Session, organization_id, request_id) -> Decimal:
    return db.scalar(
        select(func.coalesce(func.sum(-StockMovement.quantity * func.coalesce(StockMovement.unit_cost, 0)), 0))
        .where(StockMovement.organization_id == organization_id, StockMovement.maintenance_id == request_id)
    )


def _book_expense(db, tenant, request):
    total = (request.labor_cost or 0) + (request.service_cost or 0) + parts_cost(db, tenant.id, request.id)
    if total:
        db.add(Expense(organization_id=tenant.id, asset_id=request.asset_id, maintenance_id=request.id,
                       kind="REPAIR", amount=total, on_date=date.today(), description=request.title,
                       currency=tenant.organization.settings.get("default_currency", "UZS")))


def open_from_schedule(db: Session, tenant: Tenant, schedule_id) -> MaintenanceRequest:
    schedule = repo.get_or_404(db, MaintenanceSchedule, tenant.id, schedule_id)
    db.refresh(schedule, with_for_update=True)
    if not schedule.is_active:
        raise conflict("reference_archived", "Schedule is inactive")
    request = report(db, tenant, {"asset_id": schedule.asset_id, "title": schedule.title,
                                  "priority": "MEDIUM", "deadline": schedule.next_due}, commit=False)
    schedule.next_due = max(schedule.next_due, date.today()) + timedelta(days=schedule.interval_days)
    db.commit()
    return request


def _adjust(db: Session, tenant: Tenant, item_id, warehouse_id, delta: Decimal) -> None:
    """Row lock plus a CHECK constraint: a balance can never become negative."""
    db.execute(
        insert(StockBalance)
        .values(organization_id=tenant.id, item_id=item_id, warehouse_id=warehouse_id, quantity=0)
        .on_conflict_do_nothing(index_elements=["item_id", "warehouse_id"])
    )
    balance = db.scalar(
        repo.scoped(StockBalance, tenant.id)
        .where(StockBalance.item_id == item_id, StockBalance.warehouse_id == warehouse_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if balance.quantity + delta < 0:
        raise conflict("insufficient_stock", "Not enough stock in this warehouse")
    balance.quantity += delta


def stock_move(db: Session, tenant: Tenant, data: dict, *, commit: bool = True) -> None:
    kind, quantity = data["kind"], data["quantity"]
    repo.get_or_404(db, StockItem, tenant.id, data["item_id"])
    repo.get_or_404(db, Warehouse, tenant.id, data["warehouse_id"])
    if kind != "ADJUSTMENT" and quantity <= 0:
        raise AppError(422, "validation_error", "Quantity must be positive")
    if data.get("maintenance_id"):
        if kind != "ISSUE":
            raise AppError(422, "validation_error", "Only issues link to maintenance")
        work = repo.get_or_404(db, MaintenanceRequest, tenant.id, data["maintenance_id"])
        if work.status in ("VERIFIED", "REJECTED"):
            raise conflict("work_closed", "The work order is closed")

    def post(warehouse_id, signed, movement_kind):
        _adjust(db, tenant, data["item_id"], warehouse_id, signed)
        db.add(StockMovement(organization_id=tenant.id, item_id=data["item_id"], warehouse_id=warehouse_id,
                             kind=movement_kind, quantity=signed, unit_cost=data.get("unit_cost"),
                             maintenance_id=data.get("maintenance_id"), note=data.get("note"),
                             actor_id=tenant.user.id))

    if kind == "TRANSFER":
        target = data.get("target_warehouse_id")
        if not target or target == data["warehouse_id"]:
            raise AppError(422, "validation_error", "Choose a different target warehouse")
        repo.get_or_404(db, Warehouse, tenant.id, target)
        post(data["warehouse_id"], -quantity, "TRANSFER_OUT")
        post(target, quantity, "TRANSFER_IN")
    else:
        post(data["warehouse_id"], -quantity if kind == "ISSUE" else quantity, kind)
    audit.record(db, f"stock.{kind.lower()}", "stock_item", data["item_id"], actor_id=tenant.user.id,
                 organization_id=tenant.id, after={"quantity": str(quantity)})
    db.flush()
    notifications.refresh_reminders(db, tenant.id)
    if commit:
        db.commit()
