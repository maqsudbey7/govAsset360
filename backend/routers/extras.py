"""Name lookup for pickers, floor plans, AI summary and the accounting connector."""

import uuid

from fastapi import APIRouter, Depends, Query, Request
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database import get_db
from dependencies import Tenant, get_tenant, require
from integrations import accounting, ai
from models import Asset, Building, Employee, Room
from repositories import tenant as repo
from routers import insight
from schemas.common import Input
from services import audit
from services.rate_limit import limiter
from utils.errors import AppError

router = APIRouter(prefix="/organizations/{org_id}", tags=["extras"])


@router.get("/names")
def names(ids: str = Query(max_length=20_000), tenant: Tenant = Depends(get_tenant), db: Session = Depends(get_db)):
    """Labels for referenced assets and employees, so lists never depend on a preloaded page."""
    try:
        wanted = [uuid.UUID(i) for i in ids.split(",") if i][:500]
    except ValueError:
        raise AppError(422, "validation_error", "Invalid identifier") from None
    result = {}
    if "assets.read" in tenant.permissions:
        query = repo.scoped(Asset, tenant.id).where(Asset.id.in_(wanted))
        if tenant.department_scope:
            query = query.where(Asset.department_id == tenant.department_scope)
        result.update({str(a.id): f"{a.inventory_number} · {a.name}" for a in db.scalars(query)})
    if "employees.read" in tenant.permissions:
        rows = db.scalars(repo.scoped(Employee, tenant.id).where(Employee.id.in_(wanted)))
        result.update({str(e.id): e.name for e in rows})
    return result


class PlanRoom(Input):
    id: uuid.UUID
    x: int = Field(ge=0, le=100)
    y: int = Field(ge=0, le=100)
    w: int = Field(ge=4, le=100)
    h: int = Field(ge=4, le=100)


@router.get("/floor-plan/{building_id}")
def floor_plan(building_id: uuid.UUID, tenant: Tenant = Depends(require("locations.read")),
               db: Session = Depends(get_db)):
    repo.get_or_404(db, Building, tenant.id, building_id)
    conditions = [Asset.organization_id == tenant.id, Asset.archived_at.is_(None), Asset.status != "DISPOSED"]
    if tenant.department_scope:
        conditions.append(Asset.department_id == tenant.department_scope)
    counts = dict(db.execute(select(Asset.room_id, func.count()).where(*conditions).group_by(Asset.room_id)).all())
    rooms = db.scalars(
        repo.scoped(Room, tenant.id).where(Room.building_id == building_id, Room.is_active)
        .order_by(Room.floor, Room.code)
    )
    return [
        {"id": r.id, "floor": r.floor, "code": r.code, "name": r.name, "assets": counts.get(r.id, 0),
         "x": r.plan_x, "y": r.plan_y, "w": r.plan_w, "h": r.plan_h}
        for r in rooms
    ]


@router.put("/floor-plan/{building_id}", status_code=204)
def save_floor_plan(building_id: uuid.UUID, rooms: list[PlanRoom],
                    tenant: Tenant = Depends(require("locations.manage")), db: Session = Depends(get_db)):
    repo.get_or_404(db, Building, tenant.id, building_id)
    if len(rooms) > 500:
        raise AppError(422, "validation_error", "Too many rooms")
    for item in rooms:
        room = repo.get_or_404(db, Room, tenant.id, item.id)
        if room.building_id != building_id:
            raise AppError(404, "not_found", "Resource not found")
        room.plan_x, room.plan_y, room.plan_w, room.plan_h = item.x, item.y, item.w, item.h
    audit.record(db, "floor_plan.saved", "building", building_id, actor_id=tenant.user.id,
                 organization_id=tenant.id, after={"rooms": len(rooms)})
    db.commit()


@router.post("/ai-summary")
def ai_summary(request: Request, tenant: Tenant = Depends(require("reports.read")), db: Session = Depends(get_db)):
    limiter.check(f"ai:{tenant.id}", 5)
    data = {
        "findings": insight.findings(tenant, db),
        "waiting": insight.tasks(tenant, db),
    }
    for item in data["findings"]:
        item.pop("link", None)
    result = ai.summarize(data, tenant.user.locale, tenant.organization.is_demo)
    audit.record(db, "ai.summary", "organization", tenant.id, actor_id=tenant.user.id, organization_id=tenant.id,
                 after={"source": result["source"]})
    db.commit()
    return result


@router.get("/accounting")
def accounting_status(tenant: Tenant = Depends(require("expenses.read"))):
    return {"configured": accounting.configured_for(tenant)}


@router.post("/accounting/send")
def accounting_send(tenant: Tenant = Depends(require("expenses.manage")), db: Session = Depends(get_db)):
    return {"sent": accounting.send(db, tenant)}
