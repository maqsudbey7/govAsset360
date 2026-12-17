"""Home tasks, global search, notifications, audit, reports, rule-based findings,
integration status and demo reset."""

import asyncio
import csv
import io
import json
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query, Response, WebSocket, WebSocketDisconnect
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from database import SessionLocal, get_db
from integrations import accounting
from dependencies import Principal, Tenant, get_active_principal, get_tenant, require
from models import (
    Asset,
    AssetRequest,
    AuditLog,
    AuthSession,
    Contract,
    Department,
    Employee,
    Expense,
    InventoryItem,
    InventorySession,
    MaintenanceRequest,
    Notification,
    User,
)
from repositories import tenant as repo
from services import audit, demo, maintenance, notifications, transfer_files, valuation
from utils import security
from utils.errors import AppError, forbidden

router = APIRouter(tags=["insight"])
org = "/organizations/{org_id}"


def _count(db, query) -> int:
    return db.scalar(select(func.count()).select_from(query.subquery())) or 0


@router.get(org + "/tasks")
def tasks(tenant: Tenant = Depends(get_tenant), db: Session = Depends(get_db)):
    """What is waiting for this person: the home page's to-do list."""
    me, have = tenant.user.id, tenant.permissions
    found = []

    def add(permission, kind, query, link):
        if permission in have and (number := _count(db, query)):
            found.append({"kind": kind, "count": number, "link": link})

    add("assets.approve", "approvals",
        repo.scoped(AssetRequest, tenant.id).where(AssetRequest.status == "PENDING", AssetRequest.requested_by != me),
        "/approvals")
    add("maintenance.manage", "new_faults",
        repo.scoped(MaintenanceRequest, tenant.id).where(MaintenanceRequest.status.in_(("REPORTED", "APPROVED"))),
        "/maintenance")
    add("maintenance.report", "my_work",
        repo.scoped(MaintenanceRequest, tenant.id).where(
            MaintenanceRequest.assignee_id == me,
            MaintenanceRequest.status.in_(("ASSIGNED", "IN_PROGRESS", "WAITING_FOR_PARTS"))),
        "/maintenance")
    add("maintenance.verify", "to_verify",
        repo.scoped(MaintenanceRequest, tenant.id).where(MaintenanceRequest.status == "COMPLETED"), "/maintenance")
    add("inventory.scan", "open_inventory",
        repo.scoped(InventorySession, tenant.id).where(
            InventorySession.status == "OPEN",
            or_(InventorySession.assigned_to == me, InventorySession.assigned_to.is_(None))),
        "/inventory")
    add("inventory.approve", "inventory_to_approve",
        repo.scoped(InventorySession, tenant.id).where(
            InventorySession.status == "SUBMITTED", InventorySession.created_by != me),
        "/inventory")
    add("contracts.approve", "contracts_to_approve",
        repo.scoped(Contract, tenant.id).where(Contract.status == "DRAFT", Contract.created_by != me), "/contracts")
    return found


@router.get(org + "/search")
def search(q: str = Query(min_length=2, max_length=100), tenant: Tenant = Depends(get_tenant),
           db: Session = Depends(get_db)):
    pattern, results = repo.contains(q), []

    def collect(permission, model, columns, build):
        if permission in tenant.permissions:
            query = repo.scoped(model, tenant.id).where(
                or_(*[c.ilike(pattern, escape="\\") for c in columns])).limit(6)
            results.extend(build(row) for row in db.scalars(query))

    if tenant.department_scope:
        hits = repo.scoped(Asset, tenant.id).where(
            Asset.department_id == tenant.department_scope,
            or_(Asset.name.ilike(pattern, escape="\\"), Asset.inventory_number.ilike(pattern, escape="\\")),
        ).limit(6)
        return [{"type": "asset", "title": a.name, "subtitle": a.inventory_number, "link": f"/assets/{a.id}"}
                for a in db.scalars(hits)]
    collect("assets.read", Asset, (Asset.name, Asset.inventory_number, Asset.serial_number),
            lambda a: {"type": "asset", "title": a.name, "subtitle": a.inventory_number, "link": f"/assets/{a.id}"})
    collect("employees.read", Employee, (Employee.name, Employee.code),
            lambda e: {"type": "employee", "title": e.name, "subtitle": e.code, "link": "/employees"})
    collect("departments.read", Department, (Department.name, Department.code),
            lambda d: {"type": "department", "title": d.name, "subtitle": d.code, "link": "/departments"})
    collect("maintenance.read", MaintenanceRequest, (MaintenanceRequest.title,),
            lambda m: {"type": "maintenance", "title": m.title, "subtitle": m.status, "link": f"/maintenance/{m.id}"})
    return results


# ---------- Notifications ----------
def _mine(tenant: Tenant):
    return (Notification.organization_id == tenant.id, Notification.user_id == tenant.user.id)


@router.get(org + "/notifications")
def list_notifications(tenant: Tenant = Depends(get_tenant), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(*_mine(tenant)).order_by(Notification.id.desc()).limit(50)).all()
    unread = _count(db, select(Notification.id).where(*_mine(tenant), Notification.read_at.is_(None)))
    return {
        "unread": unread,
        "muted": tenant.user.muted_notifications or [],
        "items": [{"id": n.id, "kind": n.kind, "params": n.params, "link": n.link, "read": n.read_at is not None,
                   "at": n.created_at} for n in rows],
    }


@router.post(org + "/notifications/read", status_code=204)
def read_all(tenant: Tenant = Depends(get_tenant), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(*_mine(tenant), Notification.read_at.is_(None))
               .values(read_at=security.now()))
    db.commit()


@router.put("/auth/muted-notifications", status_code=204)
def mute(kinds: list[str], principal: Principal = Depends(get_active_principal), db: Session = Depends(get_db)):
    if len(kinds) > 30 or any(len(k) > 40 for k in kinds):
        raise AppError(422, "validation_error", "Invalid list")
    principal.user.muted_notifications = sorted(set(kinds))
    db.commit()


def _socket_user(token: str, org_id: uuid.UUID):
    decoded = security.decode_access_token(token)
    if decoded is None:
        return None
    user_id, session_id = decoded
    with SessionLocal() as db:
        session = db.get(AuthSession, session_id)
        if not session or session.revoked_at or session.user_id != user_id:
            return None
        try:
            tenant = get_tenant(org_id, Principal(db.get_one(User, user_id), session_id), db)
        except AppError:
            return None
        return tenant.user.id


def _unread(org_id, user_id) -> int:
    with SessionLocal() as db:
        return _count(db, select(Notification.id).where(
            Notification.organization_id == org_id, Notification.user_id == user_id, Notification.read_at.is_(None)))


@router.websocket(org + "/ws")
async def live(socket: WebSocket, org_id: uuid.UUID):
    """The token arrives as the first message so it never appears in URLs or logs."""
    await socket.accept()
    try:
        token = await asyncio.wait_for(socket.receive_text(), 10)
        user_id = await asyncio.to_thread(_socket_user, token, org_id)
        if user_id is None:
            await socket.close(code=4401)
            return
        last = None
        # Ends after the access token's lifetime; the client reconnects with a fresh one.
        for _ in range(180):
            current = await asyncio.to_thread(_unread, org_id, user_id)
            if current != last:
                await socket.send_json({"unread": current})
                last = current
            await asyncio.sleep(5)
        await socket.close()
    except (WebSocketDisconnect, TimeoutError, RuntimeError):
        return


# ---------- Audit ----------
def _audit_query(tenant, action, entity, since, until):
    query = select(AuditLog).where(AuditLog.organization_id == tenant.id).order_by(AuditLog.id.desc())
    if action:
        query = query.where(AuditLog.action.ilike(repo.contains(action), escape="\\"))
    if entity:
        query = query.where(AuditLog.entity_type == entity)
    if since:
        query = query.where(AuditLog.created_at >= since)
    if until:
        query = query.where(AuditLog.created_at < until + timedelta(days=1))
    return query


def _audit_rows(db, rows):
    ids = {r.actor_id for r in rows if r.actor_id}
    names = dict(db.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all()) if ids else {}
    return [{"id": r.id, "at": r.created_at, "actor": names.get(r.actor_id), "action": r.action,
             "entity_type": r.entity_type, "entity_id": r.entity_id, "before": r.before, "after": r.after,
             "ip": (r.request_meta or {}).get("ip")} for r in rows]


@router.get(org + "/audit")
def audit_log(action: str | None = Query(None, max_length=80), entity: str | None = Query(None, max_length=60),
              since: date | None = None, until: date | None = None, page: int = Query(1, ge=1),
              page_size: int = Query(30, ge=1, le=200), tenant: Tenant = Depends(require("audit.read")),
              db: Session = Depends(get_db)):
    rows, total = repo.paginate(db, _audit_query(tenant, action, entity, since, until), page, page_size)
    return {"items": _audit_rows(db, rows), "total": total, "page": page, "page_size": page_size}


def _sheet(columns, rows, fmt: str, name: str) -> Response:
    table = [[transfer_files._safe(v if isinstance(v, str | int | float) or v is None else str(v)) for v in row]
             for row in rows]
    if fmt == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(columns)
        writer.writerows(table)
        content, media = buffer.getvalue().encode("utf-8-sig"), "text/csv"
    else:
        from openpyxl import Workbook

        book, output = Workbook(), io.BytesIO()
        book.active.append(columns)
        for row in table:
            book.active.append(row)
        book.save(output)
        content, media = output.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{name}.{fmt}"'})


@router.get(org + "/audit/export")
def audit_export(format: str = Query("csv", pattern="^(csv|xlsx)$"), action: str | None = None,
                 entity: str | None = None, since: date | None = None, until: date | None = None,
                 tenant: Tenant = Depends(require("audit.read")), db: Session = Depends(get_db)):
    rows = _audit_rows(db, db.scalars(_audit_query(tenant, action, entity, since, until).limit(10_000)).all())
    audit.record(db, "audit.exported", "audit", actor_id=tenant.user.id, organization_id=tenant.id)
    db.commit()
    columns = ["at", "actor", "action", "entity_type", "entity_id", "ip", "before", "after"]
    return _sheet(columns, [[json.dumps(r[c], ensure_ascii=False) if c in ("before", "after") and r[c] else r[c]
                             for c in columns] for r in rows], format, "audit")


# ---------- Reports ----------
def _report(db: Session, tenant: Tenant, name: str) -> tuple[list[str], list[list]]:
    live = (Asset.organization_id == tenant.id, Asset.archived_at.is_(None), Asset.status != "DISPOSED")
    if name == "departments":
        rows = db.execute(
            select(Department.name, Asset.currency, func.count(Asset.id), func.sum(Asset.acquisition_value))
            .join(Asset, Asset.department_id == Department.id).where(*live)
            .group_by(Department.name, Asset.currency).order_by(Department.name))
        return ["department", "currency", "assets", "acquisition_value"], [list(r) for r in rows]
    if name == "maintenance":
        rows = db.execute(
            select(Asset.inventory_number, Asset.name, func.count(MaintenanceRequest.id),
                   func.sum(func.coalesce(MaintenanceRequest.labor_cost, 0)
                            + func.coalesce(MaintenanceRequest.service_cost, 0)))
            .join(MaintenanceRequest, MaintenanceRequest.asset_id == Asset.id)
            .where(Asset.organization_id == tenant.id)
            .group_by(Asset.id).order_by(func.count(MaintenanceRequest.id).desc()).limit(1000))
        return ["inventory_number", "asset", "requests", "labor_and_service_cost"], [list(r) for r in rows]
    if name == "expenses":
        month = func.to_char(Expense.on_date, "YYYY-MM")
        rows = db.execute(
            select(month, Expense.kind, Expense.currency, func.sum(Expense.amount))
            .where(Expense.organization_id == tenant.id).group_by(month, Expense.kind, Expense.currency)
            .order_by(month.desc(), Expense.kind))
        return ["month", "kind", "currency", "amount"], [list(r) for r in rows]
    if name == "inventory":
        rows = db.execute(
            select(InventorySession.name, InventorySession.status, InventoryItem.result, func.count())
            .join(InventoryItem, InventoryItem.session_id == InventorySession.id)
            .where(InventorySession.organization_id == tenant.id)
            .group_by(InventorySession.id, InventoryItem.result).order_by(InventorySession.name, InventoryItem.result))
        return ["session", "status", "result", "assets"], [list(r) for r in rows]
    if name == "valuation":
        if "valuation.read" not in tenant.permissions:
            raise forbidden()
        rows = []
        for asset in db.scalars(select(Asset).where(*live).order_by(Asset.inventory_number).limit(2000)):
            e = valuation.estimate(db, tenant.id, asset)
            rows.append([asset.inventory_number, asset.name, e["currency"], e["base_value"], e["current_value"],
                         e["method"] or ""])
        return ["inventory_number", "asset", "currency", "base_value", "estimated_value", "method"], rows
    raise AppError(404, "not_found", "Unknown report")


@router.get(org + "/reports/{name}")
def report(name: str, format: str = Query("json", pattern="^(json|csv|xlsx)$"),
           tenant: Tenant = Depends(require("reports.read")), db: Session = Depends(get_db)):
    columns, rows = _report(db, tenant, name)
    if format == "json":
        return {"columns": columns, "rows": [[v if v is None else str(v) for v in r] for r in rows[:500]]}
    return _sheet(columns, rows, format, name)


@router.get(org + "/findings")
def findings(tenant: Tenant = Depends(require("reports.read")), db: Session = Depends(get_db)):
    """Fixed, explainable rules over the organization's data. Not AI; a person decides what to do."""
    today = date.today()
    live = (Asset.organization_id == tenant.id, Asset.archived_at.is_(None), Asset.status != "DISPOSED")
    out = []
    for asset_id, name, number in db.execute(
        select(Asset.id, Asset.name, func.count(MaintenanceRequest.id))
        .join(MaintenanceRequest, MaintenanceRequest.asset_id == Asset.id)
        .where(Asset.organization_id == tenant.id, MaintenanceRequest.status != "REJECTED",
               MaintenanceRequest.created_at >= today - timedelta(days=365))
        .group_by(Asset.id).having(func.count(MaintenanceRequest.id) >= 3).limit(10)
    ):
        out.append({"kind": "repeated_failures", "title": name, "count": number, "link": f"/assets/{asset_id}"})
    verified = (select(InventoryItem.asset_id).where(
        InventoryItem.organization_id == tenant.id, InventoryItem.result.in_(("OK", "MISPLACED", "CONDITION")),
        InventoryItem.scanned_at >= today - timedelta(days=365)))
    for kind, condition, link in (
        ("not_verified", Asset.id.not_in(verified), "/inventory"),
        ("no_room", Asset.room_id.is_(None), "/assets"),
        ("no_responsible", Asset.employee_id.is_(None) & (Asset.status == "IN_USE"), "/assets"),
        ("bad_condition", Asset.condition.in_(("POOR", "UNUSABLE")), "/assets"),
    ):
        number = _count(db, select(Asset.id).where(*live, condition))
        if number:
            out.append({"kind": kind, "count": number, "link": link})
    average = db.scalar(select(func.avg(Expense.amount)).where(
        Expense.organization_id == tenant.id, Expense.kind.in_(("REPAIR", "MAINTENANCE"))))
    if average:
        for expense in db.scalars(select(Expense).where(
            Expense.organization_id == tenant.id, Expense.kind.in_(("REPAIR", "MAINTENANCE")),
            Expense.amount > average * 3).limit(5)):
            out.append({"kind": "unusual_expense", "title": expense.description, "count": float(expense.amount),
                        "link": "/expenses"})
    return out


@router.get(org + "/integrations")
def integrations(tenant: Tenant = Depends(require("organization.read"))):
    """Honest status: none of the external systems is connected."""
    from config import get_settings

    email = "CONFIGURED" if get_settings().smtp_host else "NOT_CONFIGURED"
    connector = "CONFIGURED" if accounting.configured_for(tenant) else "NOT_CONFIGURED"
    assistant = "CONFIGURED" if get_settings().ai_enabled else "NOT_CONFIGURED"
    return [
        {"key": "email", "status": email},
        {"key": "accounting", "status": connector},
        {"key": "ai", "status": assistant},
        *({"key": k, "status": "NOT_IMPLEMENTED"} for k in ("state_property", "erp", "identity", "gis", "sms")),
    ]


@router.post(org + "/demo-reset")
def demo_reset(tenant: Tenant = Depends(require("demo.reset")), db: Session = Depends(get_db)):
    return {"organization_id": demo.reset(db, tenant)}
