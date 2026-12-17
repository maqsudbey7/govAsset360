"""Registry rules: registration, direct edits, archiving, approval requests and history."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from dependencies import Tenant
from models import (
    Asset,
    AssetCategory,
    AssetEvent,
    AssetRequest,
    Building,
    Department,
    Employee,
    Room,
    User,
)
from repositories import tenant as repo
from services import audit, notifications
from utils import security
from utils.errors import AppError, conflict, forbidden

REF_FIELDS = {
    "category_id": AssetCategory,
    "department_id": Department,
    "room_id": Room,
    "employee_id": Employee,
}


def plain(value):
    if isinstance(value, uuid.UUID | Decimal | date | datetime):
        return str(value)
    return value


def label(db: Session, field: str, value):
    """History stores names, not ids, so it stays readable after later renames."""
    if value is None or field not in REF_FIELDS:
        return plain(value)
    row = db.get(REF_FIELDS[field], value)
    return row.name if row else str(value)


def record_event(db: Session, asset: Asset, kind: str, actor_id, changes: dict, note: str | None = None):
    db.add(
        AssetEvent(
            organization_id=asset.organization_id,
            asset_id=asset.id,
            kind=kind,
            actor_id=actor_id,
            changes=changes,
            note=note,
        )
    )
    audit.record(
        db,
        f"asset.{kind}",
        "asset",
        asset.id,
        actor_id=actor_id,
        organization_id=asset.organization_id,
        after=changes,
    )


def active_ref(db: Session, organization_id, field: str, value):
    row = repo.get_or_404(db, REF_FIELDS[field], organization_id, value)
    if not row.is_active:
        raise conflict("reference_archived", "The selected record is archived")
    return row


def inventory_number_taken(db: Session, organization_id, number: str, exclude=None) -> bool:
    query = select(Asset.id).where(
        Asset.organization_id == organization_id, func.lower(Asset.inventory_number) == number.lower()
    )
    if exclude:
        query = query.where(Asset.id != exclude)
    return db.scalar(query.limit(1)) is not None


def serial_taken(db: Session, organization_id, serial: str, manufacturer: str | None, exclude=None) -> bool:
    query = select(Asset.id).where(
        Asset.organization_id == organization_id,
        func.lower(Asset.serial_number) == serial.lower(),
        func.lower(func.coalesce(Asset.manufacturer, "")) == (manufacturer or "").lower(),
    )
    if exclude:
        query = query.where(Asset.id != exclude)
    return db.scalar(query.limit(1)) is not None


def register(db: Session, tenant: Tenant, data: dict, *, commit: bool = True) -> Asset:
    allow_duplicate = data.pop("allow_duplicate_serial", False)
    data["currency"] = data.get("currency") or tenant.organization.settings.get("default_currency", "UZS")
    for field in ("category_id", "department_id", "room_id"):
        if data.get(field):
            active_ref(db, tenant.id, field, data[field])
    if inventory_number_taken(db, tenant.id, data["inventory_number"]):
        raise conflict("inventory_number_taken", "Inventory number is already registered")
    if (
        data.get("serial_number")
        and not allow_duplicate
        and serial_taken(db, tenant.id, data["serial_number"], data.get("manufacturer"))
    ):
        raise conflict("duplicate_serial", "An asset with this serial number already exists")
    asset = Asset(organization_id=tenant.id, **data)
    db.add(asset)
    db.flush()
    changes = {
        f: [None, label(db, f, data[f])]
        for f in ("inventory_number", "name", "category_id", "department_id", "room_id", "status")
        if data.get(f) is not None
    }
    record_event(db, asset, "registered", tenant.user.id, changes)
    if commit:
        db.commit()
    return asset


def visible(db: Session, tenant: Tenant, asset_id) -> Asset:
    """Tenant check plus the department manager's scope."""
    asset = repo.get_or_404(db, Asset, tenant.id, asset_id)
    if tenant.department_scope and asset.department_id != tenant.department_scope:
        raise AppError(404, "not_found", "Resource not found")
    return asset


def lock(db: Session, organization_id, asset_id) -> Asset:
    asset = db.scalar(
        repo.scoped(Asset, organization_id).where(Asset.id == asset_id).with_for_update()
    )
    if asset is None:
        raise AppError(404, "not_found", "Resource not found")
    return asset


def _ensure_editable(asset: Asset) -> None:
    if asset.archived_at or asset.status == "DISPOSED":
        raise conflict("asset_closed", "Archived or disposed assets cannot be changed")


def update(db: Session, tenant: Tenant, asset_id, changes: dict) -> Asset:
    allow_duplicate = changes.pop("allow_duplicate_serial", False)
    asset = lock(db, tenant.id, asset_id)
    _ensure_editable(asset)
    if any(changes.get(f, "") is None for f in ("inventory_number", "name", "category_id", "currency", "condition")):
        raise AppError(422, "validation_error", "Field cannot be null")
    changes = {k: v for k, v in changes.items() if getattr(asset, k) != v}
    if "category_id" in changes:
        active_ref(db, tenant.id, "category_id", changes["category_id"])
    if "inventory_number" in changes and inventory_number_taken(
        db, tenant.id, changes["inventory_number"], exclude=asset.id
    ):
        raise conflict("inventory_number_taken", "Inventory number is already registered")
    serial = changes.get("serial_number", asset.serial_number)
    if (
        serial
        and not allow_duplicate
        and ("serial_number" in changes or "manufacturer" in changes)
        and serial_taken(db, tenant.id, serial, changes.get("manufacturer", asset.manufacturer), exclude=asset.id)
    ):
        raise conflict("duplicate_serial", "An asset with this serial number already exists")
    if changes:
        diff = {f: [label(db, f, getattr(asset, f)), label(db, f, v)] for f, v in changes.items()}
        for field, value in changes.items():
            setattr(asset, field, value)
        record_event(db, asset, "updated", tenant.user.id, diff)
        db.commit()
        db.refresh(asset)
    return asset


def archive(db: Session, tenant: Tenant, asset_id, reason: str) -> Asset:
    asset = lock(db, tenant.id, asset_id)
    if asset.archived_at:
        raise conflict("asset_closed", "Asset is already archived")
    if _pending(db, asset.id):
        raise conflict("request_pending", "A request for this asset is awaiting approval")
    asset.archived_at = security.now()
    record_event(db, asset, "archived", tenant.user.id, {}, reason)
    db.commit()
    db.refresh(asset)
    return asset


def _pending(db: Session, asset_id) -> bool:
    return (
        db.scalar(
            select(AssetRequest.id).where(AssetRequest.asset_id == asset_id, AssetRequest.status == "PENDING")
        )
        is not None
    )


def _plan(db: Session, asset: Asset, kind: str, payload: dict) -> dict:
    """Validates a request against the asset's current state and returns the field changes."""
    org = asset.organization_id

    def ref(field: str) -> uuid.UUID:
        value = payload.get(field)
        if not value:
            raise AppError(422, "validation_error", f"{field} is required")
        value = uuid.UUID(str(value))
        active_ref(db, org, field, value)
        return value

    changes: dict = {}
    if kind == "assign":
        changes = {"employee_id": ref("employee_id")}
        if asset.status in ("ACTIVE", "IN_STORAGE"):
            changes["status"] = "IN_USE"
    elif kind == "unassign":
        changes = {"employee_id": None}
        if asset.status == "IN_USE":
            changes["status"] = "IN_STORAGE"
    elif kind == "transfer":
        changes = {"department_id": ref("department_id")}
        if changes["department_id"] == asset.department_id:
            raise conflict("no_change", "The asset already belongs to this department")
        if payload.get("room_id"):
            changes["room_id"] = ref("room_id")
        changes["employee_id"] = ref("employee_id") if payload.get("employee_id") else None
    elif kind == "relocate":
        changes = {"room_id": ref("room_id")}
    elif kind == "status":
        if not payload.get("status"):
            raise AppError(422, "validation_error", "status is required")
        changes = {"status": payload["status"]}
    elif kind == "decommission":
        if asset.decommission_started_at:
            raise conflict("no_change", "Decommissioning has already started")
        changes = {"decommission_started_at": security.now()}
    elif kind == "dispose":
        if not asset.decommission_started_at:
            raise conflict("decommission_required", "Decommissioning must be approved first")
        changes = {"status": "DISPOSED", "employee_id": None}

    changes = {k: v for k, v in changes.items() if getattr(asset, k) != v}
    if not changes:
        raise conflict("no_change", "The request would not change anything")
    return changes


def create_request(db: Session, tenant: Tenant, asset_id, data: dict) -> AssetRequest:
    visible(db, tenant, asset_id)
    asset = lock(db, tenant.id, asset_id)
    _ensure_editable(asset)
    if _pending(db, asset.id):
        raise conflict("request_pending", "A request for this asset is awaiting approval")
    kind, reason = data.pop("kind"), data.pop("reason")
    payload = {k: str(v) for k, v in data.items() if v is not None}
    _plan(db, asset, kind, payload)
    request = AssetRequest(
        organization_id=tenant.id,
        asset_id=asset.id,
        kind=kind,
        payload=payload,
        reason=reason,
        requested_by=tenant.user.id,
    )
    if kind == "transfer":
        request.previous_status = asset.status
        asset.status = "TRANSFER_PENDING"
    db.add(request)
    db.flush()
    record_event(db, asset, "requested", tenant.user.id, {"request": [None, kind]}, reason)
    approvers = set(notifications.recipients(db, tenant.id, "assets.approve")) - {tenant.user.id}
    notifications.notify(db, tenant.id, approvers, "approval_needed", {"title": asset.name}, "/approvals",
                         f"request:{request.id}")
    db.commit()
    return request


def decide(db: Session, tenant: Tenant, request_id, approve: bool, note: str | None) -> AssetRequest:
    request = repo.get_or_404(db, AssetRequest, tenant.id, request_id)
    asset = lock(db, tenant.id, request.asset_id)  # same lock order as create_request
    db.refresh(request, with_for_update=True)
    if request.status != "PENDING":
        raise conflict("already_decided", "The request has already been decided")
    if request.requested_by == tenant.user.id:
        raise forbidden("self_approval", "You cannot decide your own request")
    levels = tenant.organization.settings.get("approval_levels", 1)
    if str(tenant.user.id) in request.approvals:
        raise conflict("already_approved", "You have already approved this request")
    if approve and len(request.approvals) + 1 < levels:
        request.approvals = [*request.approvals, str(tenant.user.id)]
        record_event(db, asset, "approval_step", tenant.user.id, {}, note)
        db.commit()
        return request
    if request.previous_status:
        asset.status = request.previous_status
    if approve:
        changes = _plan(db, asset, request.kind, request.payload)
        diff = {f: [label(db, f, getattr(asset, f)), label(db, f, v)] for f, v in changes.items()}
        for field, value in changes.items():
            setattr(asset, field, value)
        record_event(db, asset, request.kind, tenant.user.id, diff, request.reason)
    else:
        record_event(db, asset, "rejected", tenant.user.id, {"request": [request.kind, None]}, note)
    request.status = "APPROVED" if approve else "REJECTED"
    if approve:
        request.approvals = [*request.approvals, str(tenant.user.id)]
    notifications.notify(db, tenant.id, [request.requested_by], f"request_{request.status.lower()}",
                         {"title": asset.name}, f"/assets/{asset.id}", f"decided:{request.id}")
    request.decided_by = tenant.user.id
    request.decided_at = security.now()
    request.decision_note = note
    db.commit()
    return request


def cancel(db: Session, tenant: Tenant, request_id) -> AssetRequest:
    request = repo.get_or_404(db, AssetRequest, tenant.id, request_id)
    asset = lock(db, tenant.id, request.asset_id)
    db.refresh(request, with_for_update=True)
    if request.requested_by != tenant.user.id:
        raise forbidden()
    if request.status != "PENDING":
        raise conflict("already_decided", "The request has already been decided")
    if request.previous_status:
        asset.status = request.previous_status
    request.status = "CANCELLED"
    record_event(db, asset, "cancelled", tenant.user.id, {"request": [request.kind, None]})
    db.commit()
    return request


def target_label(db: Session, request: AssetRequest) -> str | None:
    parts = [
        label(db, field, uuid.UUID(request.payload[field]))
        for field in ("department_id", "room_id", "employee_id")
        if field in request.payload
    ]
    if "status" in request.payload:
        parts.append(request.payload["status"])
    return ", ".join(parts) or None


def filtered(organization_id, filters: dict) -> Select:
    """One query definition shared by the list and the export."""
    query = (
        select(
            Asset,
            AssetCategory.name,
            Department.name,
            Building.id,
            Building.name,
            Room.floor,
            Room.name,
            Room.code,
            Employee.name,
        )
        .join(AssetCategory, AssetCategory.id == Asset.category_id)
        .outerjoin(Department, Department.id == Asset.department_id)
        .outerjoin(Room, Room.id == Asset.room_id)
        .outerjoin(Building, Building.id == Room.building_id)
        .outerjoin(Employee, Employee.id == Asset.employee_id)
        .where(Asset.organization_id == organization_id)
        .order_by(Asset.inventory_number, Asset.id)
    )
    if filters.get("q"):
        pattern = repo.contains(filters["q"])
        columns = (Asset.name, Asset.inventory_number, Asset.serial_number, Asset.model, Asset.manufacturer)
        query = query.where(or_(*[c.ilike(pattern, escape="\\") for c in columns]))
    for field in ("category_id", "department_id", "room_id", "employee_id", "status", "condition"):
        if filters.get(field):
            query = query.where(getattr(Asset, field) == filters[field])
    if filters.get("building_id"):
        query = query.where(Building.id == filters["building_id"])
    if filters.get("acquired_from"):
        query = query.where(Asset.acquisition_date >= filters["acquired_from"])
    if filters.get("acquired_to"):
        query = query.where(Asset.acquisition_date <= filters["acquired_to"])
    archived = bool(filters.get("archived"))
    return query.where(Asset.archived_at.is_not(None) if archived else Asset.archived_at.is_(None))


def serialize(row) -> dict:
    asset, category, department, building_id, building, floor, room, room_code, employee = row
    data = {c.name: getattr(asset, c.name) for c in Asset.__table__.columns}
    data.update(
        category_name=category,
        department_name=department,
        building_id=building_id,
        building_name=building,
        floor=floor,
        room_name=f"{room_code} · {room}" if room else None,
        employee_name=employee,
    )
    return data


def one(db: Session, organization_id, asset_id) -> dict:
    asset = repo.get_or_404(db, Asset, organization_id, asset_id)
    query = filtered(organization_id, {"archived": asset.archived_at is not None})
    return serialize(db.execute(query.where(Asset.id == asset.id)).one())


def user_names(db: Session, ids) -> dict:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict(db.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all())
