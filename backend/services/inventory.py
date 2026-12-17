"""QR references, physical verification sessions and discrepancies."""

import hashlib
import hmac
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config import get_settings
from dependencies import Tenant
from models import Asset, Building, InventoryItem, InventorySession, Room
from repositories import tenant as repo
from services import assets, audit, notifications
from utils import security
from utils.errors import AppError, conflict, forbidden


def _signature(asset_id: uuid.UUID) -> str:
    key = get_settings().jwt_secret.encode()
    return hmac.new(key, b"qr:" + asset_id.bytes, hashlib.sha256).hexdigest()[:16]


def qr_code(asset_id: uuid.UUID) -> str:
    """Opaque signed reference: no names, values or locations are encoded."""
    return f"GA1.{asset_id.hex}.{_signature(asset_id)}"


def resolve(db: Session, organization_id, code: str) -> Asset:
    """Accepts a signed QR reference or a typed inventory number."""
    code = code.strip()
    if code.startswith("GA1."):
        parts = code.split(".")
        try:
            asset_id = uuid.UUID(hex=parts[1])
        except (ValueError, IndexError):
            raise AppError(400, "invalid_qr", "Unreadable code") from None
        if len(parts) != 3 or not hmac.compare_digest(parts[2], _signature(asset_id)):
            raise AppError(400, "invalid_qr", "Code signature is not valid")
        return repo.get_or_404(db, Asset, organization_id, asset_id)
    asset = db.scalar(
        repo.scoped(Asset, organization_id).where(func.lower(Asset.inventory_number) == code.lower())
    )
    if asset is None:
        raise AppError(404, "not_found", "Resource not found")
    return asset


def create_session(db: Session, tenant: Tenant, data: dict) -> InventorySession:
    """Freezes the expected state of every asset in scope."""
    query = repo.scoped(Asset, tenant.id).where(Asset.archived_at.is_(None), Asset.status != "DISPOSED")
    if data.get("department_id"):
        query = query.where(Asset.department_id == data["department_id"])
    if data.get("building_id"):
        repo.get_or_404(db, Building, tenant.id, data["building_id"])
        query = query.join(Room, Room.id == Asset.room_id).where(Room.building_id == data["building_id"])
    in_scope = db.scalars(query).all()
    if not in_scope:
        raise conflict("empty_scope", "No assets match the chosen scope")
    session = InventorySession(organization_id=tenant.id, created_by=tenant.user.id, **data)
    db.add(session)
    db.flush()
    db.add_all(
        InventoryItem(
            organization_id=tenant.id,
            session_id=session.id,
            asset_id=a.id,
            expected_room_id=a.room_id,
            expected_condition=a.condition,
        )
        for a in in_scope
    )
    audit.record(db, "inventory.created", "inventory_session", session.id, actor_id=tenant.user.id,
                 organization_id=tenant.id, after={"name": session.name, "assets": len(in_scope)})
    notifications.notify(db, tenant.id, [session.assigned_to], "inventory_assigned", {"title": session.name},
                         f"/inventory/{session.id}", f"assigned:{session.id}")
    db.commit()
    return session


def scan(db: Session, tenant: Tenant, session_id, data: dict) -> InventoryItem:
    """Records one verification. Offline clients send `scanned_at`; an older scan never
    overwrites a newer one, and a different user's result is reported as a conflict."""
    session = repo.get_or_404(db, InventorySession, tenant.id, session_id)
    if session.status != "OPEN":
        raise conflict("session_closed", "The session is no longer open")
    asset = resolve(db, tenant.id, data["code"])
    item = db.scalar(
        repo.scoped(InventoryItem, tenant.id)
        .where(InventoryItem.session_id == session.id, InventoryItem.asset_id == asset.id)
        .with_for_update()
    )
    if item is None:
        raise conflict("not_in_scope", "This asset is not part of the session")
    if data.get("actual_room_id"):
        repo.get_or_404(db, Room, tenant.id, data["actual_room_id"])
    when = min(data.get("scanned_at") or security.now(), security.now())
    if item.result != "PENDING":
        if item.scanned_by != tenant.user.id and not data.get("overwrite"):
            raise conflict("already_verified", "Already verified by another user")
        if item.scanned_at and when < item.scanned_at:
            return item

    item.actual_room_id = data.get("actual_room_id") or item.expected_room_id
    item.actual_condition = data.get("actual_condition") or item.expected_condition
    item.note = data.get("note")
    item.scanned_at, item.scanned_by = when, tenant.user.id
    if data.get("missing"):
        item.result, item.actual_room_id = "MISSING", None
    elif item.actual_room_id != item.expected_room_id:
        item.result = "MISPLACED"
    elif item.actual_condition != item.expected_condition:
        item.result = "CONDITION"
    else:
        item.result = "OK"
    db.commit()
    return item


def submit(db: Session, tenant: Tenant, session_id) -> InventorySession:
    session = repo.get_or_404(db, InventorySession, tenant.id, session_id)
    if session.status != "OPEN":
        raise conflict("session_closed", "The session is no longer open")
    session.status = "SUBMITTED"
    # Anything never scanned is reported as missing for the approver to review.
    for item in db.scalars(
        repo.scoped(InventoryItem, tenant.id).where(
            InventoryItem.session_id == session.id, InventoryItem.result == "PENDING"
        )
    ):
        item.result = "MISSING"
    audit.record(db, "inventory.submitted", "inventory_session", session.id, actor_id=tenant.user.id,
                 organization_id=tenant.id)
    notifications.notify(db, tenant.id, notifications.recipients(db, tenant.id, "inventory.approve"),
                         "inventory_submitted", {"title": session.name}, f"/inventory/{session.id}",
                         f"submitted:{session.id}")
    db.commit()
    return session


def approve(db: Session, tenant: Tenant, session_id) -> InventorySession:
    """Confirms results. Writes history; location/status changes still go through approvals."""
    session = repo.get_or_404(db, InventorySession, tenant.id, session_id)
    if session.status != "SUBMITTED":
        raise conflict("not_submitted", "The session has not been submitted")
    if session.created_by == tenant.user.id:
        raise forbidden("self_approval", "Another person must approve this session")
    session.status, session.approved_by, session.approved_at = "APPROVED", tenant.user.id, security.now()
    items = db.scalars(repo.scoped(InventoryItem, tenant.id).where(InventoryItem.session_id == session.id)).all()
    for item in items:
        asset = db.get_one(Asset, item.asset_id)
        assets.record_event(db, asset, "verified", item.scanned_by, {"result": [None, item.result]}, session.name)
        if item.result == "MISSING":
            notifications.notify(db, tenant.id, notifications.recipients(db, tenant.id, "assets.approve"),
                                 "asset_missing", {"title": f"{asset.inventory_number} {asset.name}"},
                                 f"/assets/{asset.id}", f"missing:{session.id}:{asset.id}")
    audit.record(db, "inventory.approved", "inventory_session", session.id, actor_id=tenant.user.id,
                 organization_id=tenant.id)
    db.commit()
    return session


def counts(db: Session, organization_id, session_ids) -> dict:
    rows = db.execute(
        select(InventoryItem.session_id, InventoryItem.result, func.count())
        .where(InventoryItem.organization_id == organization_id, InventoryItem.session_id.in_(session_ids))
        .group_by(InventoryItem.session_id, InventoryItem.result)
    )
    result: dict = {i: {} for i in session_ids}
    for session_id, kind, number in rows:
        result[session_id][kind] = number
    return result
