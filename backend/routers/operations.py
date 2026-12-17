"""Inventory, QR, maintenance, warehouse, vehicles, contracts, finance and attachments."""

import io
import uuid
from datetime import date
from decimal import Decimal
from urllib.parse import quote

import segno
from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database import get_db
from dependencies import Tenant, get_tenant, require
from models import (
    Asset,
    AssetCategory,
    Attachment,
    Building,
    Contract,
    DepreciationRule,
    Employee,
    Expense,
    FuelRecord,
    InventoryItem,
    InventorySession,
    MaintenanceLog,
    MaintenanceRequest,
    MaintenanceSchedule,
    Membership,
    Room,
    StockBalance,
    StockItem,
    StockMovement,
    User,
    Valuation,
    Vehicle,
    Warehouse,
)
from repositories import tenant as repo
from schemas import operations as s
from services import assets, audit, inventory, maintenance, valuation
from services.crud import resource
from services.storage import detect, get_storage
from utils.errors import AppError, conflict, forbidden

router = APIRouter(prefix="/organizations/{org_id}", tags=["operations"])


def _names(db: Session, model, ids, column="name") -> dict:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict(db.execute(select(model.id, getattr(model, column)).where(model.id.in_(ids))).all())


def _page(items, total, page, size):
    return {"items": items, "total": total, "page": page, "page_size": size}


@router.get("/people")
def people(tenant: Tenant = Depends(get_tenant), db: Session = Depends(get_db)):
    """Names of active members, for choosing technicians and inventory officers."""
    if not {"maintenance.manage", "inventory.manage", "users.read"} & tenant.permissions:
        raise forbidden()
    rows = db.execute(
        select(User.id, User.full_name)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.organization_id == tenant.id, Membership.is_active)
        .order_by(User.full_name)
    )
    return [{"id": i, "name": n} for i, n in rows]


# ---------- QR ----------
@router.get("/assets/{asset_id}/qr")
def qr_image(asset_id: uuid.UUID, tenant: Tenant = Depends(require("assets.read")), db: Session = Depends(get_db)):
    assets.visible(db, tenant, asset_id)
    buffer = io.BytesIO()
    segno.make(inventory.qr_code(asset_id), error="m").save(buffer, kind="svg", scale=6, border=2)
    return Response(buffer.getvalue(), media_type="image/svg+xml")


@router.get("/labels")
def labels(
    ids: str = Query(max_length=4000),
    tenant: Tenant = Depends(require("assets.read")),
    db: Session = Depends(get_db),
):
    """Data for printing QR labels (up to 100 at once)."""
    try:
        wanted = [uuid.UUID(i) for i in ids.split(",") if i][:100]
    except ValueError:
        raise AppError(422, "validation_error", "Invalid identifier") from None
    query = repo.scoped(Asset, tenant.id).where(Asset.id.in_(wanted)).order_by(Asset.inventory_number)
    if tenant.department_scope:
        query = query.where(Asset.department_id == tenant.department_scope)
    rows = db.scalars(query)
    return [
        {"id": a.id, "name": a.name, "inventory_number": a.inventory_number,
         "svg": segno.make(inventory.qr_code(a.id), error="m").svg_inline(scale=4, border=1)}
        for a in rows
    ]


@router.get("/lookup")
def lookup(
    code: str = Query(max_length=100),
    tenant: Tenant = Depends(require("assets.read")),
    db: Session = Depends(get_db),
):
    asset = inventory.resolve(db, tenant.id, code)
    assets.visible(db, tenant, asset.id)
    return assets.one(db, tenant.id, asset.id)


# ---------- Inventory sessions ----------
def _session_out(db, tenant, rows):
    counts = inventory.counts(db, tenant.id, [r.id for r in rows])
    names = _names(db, User, [i for r in rows for i in (r.assigned_to, r.approved_by, r.created_by)], "full_name")
    return [
        {
            "id": r.id, "name": r.name, "status": r.status, "due_date": r.due_date,
            "department_id": r.department_id, "building_id": r.building_id,
            "assigned_to_name": names.get(r.assigned_to), "approved_by_name": names.get(r.approved_by),
            "created_by": r.created_by, "counts": counts[r.id], "total": sum(counts[r.id].values()),
        }
        for r in rows
    ]


@router.get("/inventory")
def sessions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    tenant: Tenant = Depends(require("inventory.read")),
    db: Session = Depends(get_db),
):
    query = repo.scoped(InventorySession, tenant.id).order_by(InventorySession.created_at.desc())
    rows, total = repo.paginate(db, query, page, page_size)
    return _page(_session_out(db, tenant, rows), total, page, page_size)


@router.post("/inventory", status_code=201)
def create_session(body: s.SessionCreate, tenant: Tenant = Depends(require("inventory.manage")),
                   db: Session = Depends(get_db)):
    data = body.model_dump()
    if data["assigned_to"] and not db.scalar(
        repo.scoped(Membership, tenant.id).where(Membership.user_id == data["assigned_to"], Membership.is_active)
    ):
        raise AppError(404, "not_found", "Resource not found")
    return _session_out(db, tenant, [inventory.create_session(db, tenant, data)])[0]


@router.get("/inventory/{session_id}")
def session_detail(session_id: uuid.UUID, result: str | None = Query(None, max_length=20),
                   tenant: Tenant = Depends(require("inventory.read")), db: Session = Depends(get_db)):
    session = repo.get_or_404(db, InventorySession, tenant.id, session_id)
    query = (
        select(InventoryItem, Asset.name, Asset.inventory_number)
        .join(Asset, Asset.id == InventoryItem.asset_id)
        .where(InventoryItem.organization_id == tenant.id, InventoryItem.session_id == session.id)
        .order_by(Asset.inventory_number)
    )
    if result:
        query = query.where(InventoryItem.result == result)
    rows = db.execute(query.limit(2000)).all()
    rooms = _names(db, Room, [i for r in rows for i in (r[0].expected_room_id, r[0].actual_room_id)])
    codes = _names(db, Room, [i for r in rows for i in (r[0].expected_room_id, r[0].actual_room_id)], "code")

    def room(value):
        return f"{codes[value]} · {rooms[value]}" if value in rooms else None

    return {
        **_session_out(db, tenant, [session])[0],
        "items": [
            {
                "id": i.id, "asset_id": i.asset_id, "asset_name": name, "inventory_number": number,
                "result": i.result, "expected_room": room(i.expected_room_id), "actual_room": room(i.actual_room_id),
                "expected_room_id": i.expected_room_id, "expected_condition": i.expected_condition,
                "actual_condition": i.actual_condition, "note": i.note, "scanned_at": i.scanned_at,
            }
            for i, name, number in rows
        ],
    }


@router.post("/inventory/{session_id}/scan")
def scan(session_id: uuid.UUID, body: s.ScanIn, tenant: Tenant = Depends(require("inventory.scan")),
         db: Session = Depends(get_db)):
    item = inventory.scan(db, tenant, session_id, body.model_dump())
    asset = db.get_one(Asset, item.asset_id)
    return {"result": item.result, "asset_id": asset.id, "asset_name": asset.name, "inventory_number": asset.inventory_number}


@router.post("/inventory/{session_id}/submit")
def submit_session(session_id: uuid.UUID, tenant: Tenant = Depends(require("inventory.scan")),
                   db: Session = Depends(get_db)):
    return _session_out(db, tenant, [inventory.submit(db, tenant, session_id)])[0]


@router.post("/inventory/{session_id}/approve")
def approve_session(session_id: uuid.UUID, tenant: Tenant = Depends(require("inventory.approve")),
                    db: Session = Depends(get_db)):
    return _session_out(db, tenant, [inventory.approve(db, tenant, session_id)])[0]


# ---------- Maintenance ----------
def _work_out(db, tenant, rows):
    asset_names = _names(db, Asset, [r.asset_id for r in rows])
    numbers = _names(db, Asset, [r.asset_id for r in rows], "inventory_number")
    users = _names(db, User, [i for r in rows for i in (r.reported_by, r.assignee_id)], "full_name")
    columns = [c.name for c in MaintenanceRequest.__table__.columns]
    return [
        {
            **{c: getattr(r, c) for c in columns},
            "asset_name": asset_names.get(r.asset_id), "inventory_number": numbers.get(r.asset_id),
            "reported_by_name": users.get(r.reported_by), "assignee_name": users.get(r.assignee_id),
            "next": [n for n, p in maintenance.TRANSITIONS.get(r.status, {}).items() if p in tenant.permissions],
        }
        for r in rows
    ]


@router.get("/maintenance")
def works(
    status: str | None = Query(None, max_length=20),
    asset_id: uuid.UUID | None = None,
    mine: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    tenant: Tenant = Depends(require("maintenance.read")),
    db: Session = Depends(get_db),
):
    query = repo.scoped(MaintenanceRequest, tenant.id).order_by(MaintenanceRequest.created_at.desc())
    if status == "OPEN":
        query = query.where(MaintenanceRequest.status.in_(maintenance.OPEN_STATUSES))
    elif status:
        query = query.where(MaintenanceRequest.status == status)
    if asset_id:
        query = query.where(MaintenanceRequest.asset_id == asset_id)
    if mine:
        query = query.where(MaintenanceRequest.assignee_id == tenant.user.id)
    if tenant.department_scope:
        own = select(Asset.id).where(Asset.organization_id == tenant.id, Asset.department_id == tenant.department_scope)
        query = query.where(MaintenanceRequest.asset_id.in_(own))
    rows, total = repo.paginate(db, query, page, page_size)
    return _page(_work_out(db, tenant, rows), total, page, page_size)


@router.post("/maintenance", status_code=201)
def report_fault(body: s.FaultIn, tenant: Tenant = Depends(require("maintenance.report")),
                 db: Session = Depends(get_db)):
    assets.visible(db, tenant, body.asset_id)
    return _work_out(db, tenant, [maintenance.report(db, tenant, body.model_dump())])[0]


@router.get("/maintenance/{work_id}")
def work_detail(work_id: uuid.UUID, tenant: Tenant = Depends(require("maintenance.read")),
                db: Session = Depends(get_db)):
    work = repo.get_or_404(db, MaintenanceRequest, tenant.id, work_id)
    assets.visible(db, tenant, work.asset_id)
    logs = db.scalars(
        repo.scoped(MaintenanceLog, tenant.id).where(MaintenanceLog.request_id == work.id)
        .order_by(MaintenanceLog.created_at)
    ).all()
    moves = db.scalars(repo.scoped(StockMovement, tenant.id).where(StockMovement.maintenance_id == work.id)).all()
    users = _names(db, User, [log.actor_id for log in logs], "full_name")
    parts = _names(db, StockItem, [m.item_id for m in moves])
    return {
        **_work_out(db, tenant, [work])[0],
        "parts_cost": maintenance.parts_cost(db, tenant.id, work.id),
        "parts": [{"name": parts.get(m.item_id), "quantity": -m.quantity, "unit_cost": m.unit_cost} for m in moves],
        "log": [{"status": x.status, "note": x.note, "actor": users.get(x.actor_id), "at": x.created_at} for x in logs],
    }


@router.post("/maintenance/{work_id}/status")
def move_work(work_id: uuid.UUID, body: s.MoveIn, tenant: Tenant = Depends(require("maintenance.read")),
              db: Session = Depends(get_db)):
    data = body.model_dump()
    return _work_out(db, tenant, [maintenance.move(db, tenant, work_id, data.pop("status"), data)])[0]


@router.post("/schedules/{schedule_id}/open", status_code=201)
def open_scheduled(schedule_id: uuid.UUID, tenant: Tenant = Depends(require("maintenance.manage")),
                   db: Session = Depends(get_db)):
    return _work_out(db, tenant, [maintenance.open_from_schedule(db, tenant, schedule_id)])[0]


resource(router, "schedules", MaintenanceSchedule, *s.Schedule, read="maintenance.read", manage="maintenance.manage",
         search=("title",), refs={"asset_id": Asset}, order=MaintenanceSchedule.next_due)

# ---------- Warehouse ----------
resource(router, "warehouses", Warehouse, *s.Warehouse, read="warehouse.read", manage="warehouse.manage",
         search=("name", "code"), refs={"building_id": Building}, unique=("code",), order=Warehouse.name)
resource(router, "stock-items", StockItem, *s.StockItem, read="warehouse.read", manage="warehouse.manage",
         search=("name", "code", "group_name"), unique=("code",), order=StockItem.name)


@router.get("/stock")
def stock(tenant: Tenant = Depends(require("warehouse.read")), db: Session = Depends(get_db)):
    rows = db.execute(
        select(StockBalance, StockItem.name, StockItem.unit, StockItem.min_level, Warehouse.name)
        .join(StockItem, StockItem.id == StockBalance.item_id)
        .join(Warehouse, Warehouse.id == StockBalance.warehouse_id)
        .where(StockBalance.organization_id == tenant.id)
        .order_by(StockItem.name, Warehouse.name)
        .limit(2000)
    ).all()
    totals: dict = {}
    for balance, *_ in rows:
        totals[balance.item_id] = totals.get(balance.item_id, 0) + balance.quantity
    return [
        {"id": b.id, "item_id": b.item_id, "item": item, "unit": unit, "warehouse": warehouse,
         "quantity": b.quantity, "low": totals[b.item_id] < minimum}
        for b, item, unit, minimum, warehouse in rows
    ]


@router.get("/stock/movements")
def movements(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
              tenant: Tenant = Depends(require("warehouse.read")), db: Session = Depends(get_db)):
    query = repo.scoped(StockMovement, tenant.id).order_by(StockMovement.created_at.desc(), StockMovement.id)
    rows, total = repo.paginate(db, query, page, page_size)
    items = _names(db, StockItem, [r.item_id for r in rows])
    stores = _names(db, Warehouse, [r.warehouse_id for r in rows])
    users = _names(db, User, [r.actor_id for r in rows], "full_name")
    return _page(
        [{"id": r.id, "item": items.get(r.item_id), "warehouse": stores.get(r.warehouse_id), "kind": r.kind,
          "quantity": r.quantity, "note": r.note, "actor": users.get(r.actor_id), "at": r.created_at} for r in rows],
        total, page, page_size,
    )


@router.post("/stock/movements", status_code=204)
def post_movement(body: s.StockMoveIn, tenant: Tenant = Depends(require("warehouse.manage")),
                  db: Session = Depends(get_db)):
    maintenance.stock_move(db, tenant, body.model_dump())


# ---------- Vehicles, contracts, expenses ----------
resource(router, "vehicles", Vehicle, *s.Vehicle, read="vehicles.read", manage="vehicles.manage",
         search=("plate", "vin", "vehicle_type"), refs={"asset_id": Asset, "driver_id": Employee},
         unique=("plate", "asset_id"), order=Vehicle.plate)
resource(router, "fuel", FuelRecord, *s.Fuel, read="vehicles.read", manage="vehicles.manage",
         refs={"vehicle_id": Vehicle}, filters=("vehicle_id",), order=FuelRecord.on_date.desc())


def _contract_rules(db, tenant, values, row):
    if values["end_date"] < values["start_date"]:
        raise AppError(422, "validation_error", "End date is before start date")
    if row and row.status != "DRAFT":
        raise conflict("contract_locked", "An approved contract cannot be edited")


ContractCreate, ContractUpdate, ContractBase = s.Contract


class ContractOut(ContractBase):
    status: str


resource(router, "contracts", Contract, ContractCreate, ContractUpdate, ContractOut, read="contracts.read",
         manage="contracts.manage", search=("number", "provider", "contract_type"), refs={"asset_id": Asset},
         unique=("number",), on_create={"created_by": lambda t: t.user.id}, validate=_contract_rules,
         order=Contract.end_date)


@router.post("/contracts/{contract_id}/{action}")
def contract_action(contract_id: uuid.UUID, action: str, tenant: Tenant = Depends(require("contracts.approve")),
                    db: Session = Depends(get_db)):
    contract = repo.get_or_404(db, Contract, tenant.id, contract_id)
    if action == "approve" and contract.status == "DRAFT":
        if contract.created_by == tenant.user.id:
            raise forbidden("self_approval", "Another person must approve this contract")
        contract.status, contract.approved_by = "APPROVED", tenant.user.id
    elif action == "terminate" and contract.status == "APPROVED":
        contract.status = "TERMINATED"
    else:
        raise conflict("invalid_transition", "Action is not allowed in this state")
    audit.record(db, f"contract.{action}", "contract", contract.id, actor_id=tenant.user.id,
                 organization_id=tenant.id)
    db.commit()
    return {"status": contract.status}


resource(router, "expenses", Expense, *s.Expense, read="expenses.read", manage="expenses.manage",
         search=("description",), refs={"asset_id": Asset, "contract_id": Contract}, filters=("asset_id", "kind"),
         order=Expense.on_date.desc())


@router.get("/expense-summary")
def expense_summary(tenant: Tenant = Depends(require("expenses.read")), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Expense.kind, Expense.currency, func.sum(Expense.amount))
        .where(Expense.organization_id == tenant.id)
        .group_by(Expense.kind, Expense.currency)
        .order_by(Expense.currency, Expense.kind)
    )
    return [{"kind": k, "currency": c, "total": t} for k, c, t in rows]


# ---------- Valuation ----------
resource(router, "depreciation", DepreciationRule, *s.Depreciation, read="valuation.read",
         manage="valuation.manage", refs={"category_id": AssetCategory}, unique=("category_id",))


@router.get("/assets/{asset_id}/valuation")
def asset_valuation(asset_id: uuid.UUID, tenant: Tenant = Depends(require("valuation.read")),
                    db: Session = Depends(get_db)):
    asset = assets.visible(db, tenant, asset_id)
    records = db.scalars(
        repo.scoped(Valuation, tenant.id).where(Valuation.asset_id == asset.id).order_by(Valuation.on_date.desc())
    ).all()
    return {
        **valuation.estimate(db, tenant.id, asset),
        "history": [{"id": v.id, "on_date": v.on_date, "value": v.value, "reason": v.reason} for v in records],
    }


@router.post("/assets/{asset_id}/valuation", status_code=201)
def add_valuation(asset_id: uuid.UUID, body: s.ValuationIn, tenant: Tenant = Depends(require("valuation.manage")),
                  db: Session = Depends(get_db)):
    asset = assets.lock(db, tenant.id, asset_id)
    db.add(Valuation(organization_id=tenant.id, asset_id=asset.id, actor_id=tenant.user.id, **body.model_dump()))
    assets.record_event(db, asset, "revalued", tenant.user.id, {"acquisition_value": [None, str(body.value)]},
                        body.reason)
    db.commit()
    return {"ok": True}


# ---------- Attachments ----------
ATTACHABLE = {
    "building": (Building, "locations.read", "locations.manage"),
    "contract": (Contract, "contracts.read", "contracts.manage"),
    "maintenance": (MaintenanceRequest, "maintenance.read", "maintenance.report"),
}


def _target(db, tenant, kind: str, entity_id, write=False):
    if kind not in ATTACHABLE:
        raise AppError(404, "not_found", "Resource not found")
    model, read, manage = ATTACHABLE[kind]
    if (manage if write else read) not in tenant.permissions:
        raise forbidden()
    repo.get_or_404(db, model, tenant.id, entity_id)


@router.get("/attachments/{kind}/{entity_id}")
def attachments(kind: str, entity_id: uuid.UUID, tenant: Tenant = Depends(get_tenant), db: Session = Depends(get_db)):
    _target(db, tenant, kind, entity_id)
    rows = db.scalars(
        repo.scoped(Attachment, tenant.id)
        .where(Attachment.entity_type == kind, Attachment.entity_id == entity_id)
        .order_by(Attachment.created_at)
    )
    return [{"id": a.id, "filename": a.filename, "label": a.label, "content_type": a.content_type} for a in rows]


@router.post("/attachments/{kind}/{entity_id}", status_code=201)
def upload(kind: str, entity_id: uuid.UUID, label: str | None = Query(None, pattern="^(before|after)$"),
           file: UploadFile = File(), tenant: Tenant = Depends(get_tenant), db: Session = Depends(get_db)):
    _target(db, tenant, kind, entity_id, write=True)
    content = file.file.read(10 * 1024 * 1024 + 1)
    if len(content) > 10 * 1024 * 1024:
        raise AppError(413, "file_too_large", "File is too large")
    detected = detect(content)
    if detected is None:
        raise AppError(400, "unsupported_file", "Allowed: JPEG, PNG, WEBP, PDF")
    name = (file.filename or "file").replace("\\", "/").rsplit("/", 1)[-1]
    row = Attachment(organization_id=tenant.id, entity_type=kind, entity_id=entity_id, label=label,
                     filename=name[-200:] or "file", content_type=detected[0], size=len(content),
                     storage_key=get_storage().save(tenant.id, content), uploaded_by=tenant.user.id)
    db.add(row)
    db.flush()
    audit.record(db, "attachment.added", kind, entity_id, actor_id=tenant.user.id, organization_id=tenant.id,
                 after={"file": row.filename})
    db.commit()
    return {"id": row.id}


@router.get("/attachments/{kind}/{entity_id}/{file_id}")
def download_attachment(kind: str, entity_id: uuid.UUID, file_id: uuid.UUID,
                        tenant: Tenant = Depends(get_tenant), db: Session = Depends(get_db)):
    _target(db, tenant, kind, entity_id)
    row = repo.get_or_404(db, Attachment, tenant.id, file_id)
    if row.entity_type != kind or row.entity_id != entity_id:
        raise AppError(404, "not_found", "Resource not found")
    return Response(get_storage().read(row.storage_key), media_type=row.content_type,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(row.filename)}"})
