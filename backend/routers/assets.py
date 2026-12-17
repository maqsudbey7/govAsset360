import hashlib
import uuid
from datetime import date
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from dependencies import Tenant, require
from models import Asset, AssetEvent, AssetFile, AssetRequest, Organization
from repositories import tenant as repo
from schemas.asset import (
    ArchiveIn,
    AssetCreate,
    AssetOut,
    AssetUpdate,
    Condition,
    DecisionIn,
    EventOut,
    FileOut,
    ImportOut,
    RequestCreate,
    RequestOut,
    Status,
)
from schemas.common import Page
from services import assets as service
from services import transfer_files
from services.storage import detect, get_storage
from utils import security
from utils.errors import AppError, conflict

router = APIRouter(prefix="/organizations/{org_id}", tags=["assets"])

MAX_UPLOAD = 10 * 1024 * 1024
MAX_IMPORT = 2 * 1024 * 1024


def _filters(
    q: str | None = Query(None, max_length=100),
    category_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    building_id: uuid.UUID | None = None,
    room_id: uuid.UUID | None = None,
    employee_id: uuid.UUID | None = None,
    status: Status | None = None,
    condition: Condition | None = None,
    acquired_from: date | None = None,
    acquired_to: date | None = None,
    archived: bool = False,
) -> dict:
    return dict(locals())


def _limit(tenant: Tenant, filters: dict) -> dict:
    return {**filters, "department_id": tenant.department_scope} if tenant.department_scope else filters


@router.get("/assets", response_model=Page[AssetOut])
def list_assets(
    filters: dict = Depends(_filters),
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(20, ge=1, le=200),
    tenant: Tenant = Depends(require("assets.read")),
    db: Session = Depends(get_db),
):
    query = service.filtered(tenant.id, _limit(tenant, filters))
    total = repo.paginate(db, query, 1, 1)[1]
    rows = db.execute(query.limit(page_size).offset((page - 1) * page_size)).all()
    return {"items": [service.serialize(r) for r in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/assets/export")
def export_assets(
    format: Literal["csv", "xlsx"] = "csv",
    filters: dict = Depends(_filters),
    tenant: Tenant = Depends(require("assets.export")),
    db: Session = Depends(get_db),
):
    query = service.filtered(tenant.id, _limit(tenant, filters)).limit(transfer_files.MAX_EXPORT_ROWS + 1)
    rows = [service.serialize(r) for r in db.execute(query).all()]
    if len(rows) > transfer_files.MAX_EXPORT_ROWS:
        raise AppError(413, "too_many_rows", "Narrow the filters before exporting")
    media = "text/csv" if format == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(
        transfer_files.export(rows, format),
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="assets.{format}"'},
    )


def _read_limited(upload: UploadFile, limit: int) -> bytes:
    content = upload.file.read(limit + 1)
    if len(content) > limit:
        raise AppError(413, "file_too_large", "File is too large")
    return content


@router.post("/assets/import", response_model=ImportOut)
def import_assets(
    file: UploadFile = File(),
    dry_run: bool = True,
    tenant: Tenant = Depends(require("assets.manage")),
    db: Session = Depends(get_db),
):
    content = _read_limited(file, MAX_IMPORT)
    return transfer_files.import_assets(db, tenant, file.filename or "", content, dry_run)


@router.post("/assets", response_model=AssetOut, status_code=201)
def register_asset(
    body: AssetCreate,
    tenant: Tenant = Depends(require("assets.manage")),
    db: Session = Depends(get_db),
):
    asset = service.register(db, tenant, body.model_dump())
    return service.one(db, tenant.id, asset.id)


@router.get("/assets/{asset_id}", response_model=AssetOut)
def get_asset(
    asset_id: uuid.UUID,
    tenant: Tenant = Depends(require("assets.read")),
    db: Session = Depends(get_db),
):
    service.visible(db, tenant, asset_id)
    return service.one(db, tenant.id, asset_id)


@router.patch("/assets/{asset_id}", response_model=AssetOut)
def update_asset(
    asset_id: uuid.UUID,
    body: AssetUpdate,
    tenant: Tenant = Depends(require("assets.manage")),
    db: Session = Depends(get_db),
):
    service.update(db, tenant, asset_id, body.model_dump(exclude_unset=True))
    return service.one(db, tenant.id, asset_id)


@router.post("/assets/{asset_id}/archive", response_model=AssetOut)
def archive_asset(
    asset_id: uuid.UUID,
    body: ArchiveIn,
    tenant: Tenant = Depends(require("assets.manage")),
    db: Session = Depends(get_db),
):
    service.archive(db, tenant, asset_id, body.reason)
    return service.one(db, tenant.id, asset_id)


@router.get("/assets/{asset_id}/history", response_model=list[EventOut])
def history(
    asset_id: uuid.UUID,
    tenant: Tenant = Depends(require("assets.read")),
    db: Session = Depends(get_db),
):
    service.visible(db, tenant, asset_id)
    events = db.scalars(
        select(AssetEvent)
        .where(AssetEvent.organization_id == tenant.id, AssetEvent.asset_id == asset_id)
        .order_by(AssetEvent.id.desc())
        .limit(200)
    ).all()
    names = service.user_names(db, [e.actor_id for e in events])
    return [
        EventOut(
            id=e.id,
            kind=e.kind,
            actor_name=names.get(e.actor_id),
            changes=e.changes,
            note=e.note,
            created_at=e.created_at,
        )
        for e in events
    ]


def _request_out(db: Session, rows: list[AssetRequest]) -> list[RequestOut]:
    names = service.user_names(db, [i for r in rows for i in (r.requested_by, r.decided_by)])
    assets = {r.asset_id: db.get(Asset, r.asset_id) for r in rows}
    levels = {
        i: db.get_one(Organization, i).settings.get("approval_levels", 1) for i in {r.organization_id for r in rows}
    }
    return [
        RequestOut(
            id=r.id,
            asset_id=r.asset_id,
            asset_name=assets[r.asset_id].name,
            inventory_number=assets[r.asset_id].inventory_number,
            kind=r.kind,
            target=service.target_label(db, r),
            reason=r.reason,
            status=r.status,
            approvals_done=len(r.approvals),
            approvals_needed=levels.get(r.organization_id, 1),
            requested_by=r.requested_by,
            requested_by_name=names.get(r.requested_by, "—"),
            decided_by_name=names.get(r.decided_by),
            decision_note=r.decision_note,
            created_at=r.created_at,
            decided_at=r.decided_at,
        )
        for r in rows
    ]


@router.post("/assets/{asset_id}/requests", response_model=RequestOut, status_code=201)
def create_request(
    asset_id: uuid.UUID,
    body: RequestCreate,
    tenant: Tenant = Depends(require("assets.request")),
    db: Session = Depends(get_db),
):
    return _request_out(db, [service.create_request(db, tenant, asset_id, body.model_dump())])[0]


@router.get("/requests", response_model=Page[RequestOut])
def list_requests(
    status: Literal["PENDING", "APPROVED", "REJECTED", "CANCELLED"] | None = None,
    asset_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1, le=100_000),
    page_size: int = Query(20, ge=1, le=100),
    tenant: Tenant = Depends(require("assets.read")),
    db: Session = Depends(get_db),
):
    query = repo.scoped(AssetRequest, tenant.id).order_by(AssetRequest.created_at.desc(), AssetRequest.id)
    if status:
        query = query.where(AssetRequest.status == status)
    if asset_id:
        query = query.where(AssetRequest.asset_id == asset_id)
    rows, total = repo.paginate(db, query, page, page_size)
    return {"items": _request_out(db, rows), "total": total, "page": page, "page_size": page_size}


@router.post("/requests/{request_id}/decision", response_model=RequestOut)
def decide(
    request_id: uuid.UUID,
    body: DecisionIn,
    tenant: Tenant = Depends(require("assets.approve")),
    db: Session = Depends(get_db),
):
    return _request_out(db, [service.decide(db, tenant, request_id, body.approve, body.note)])[0]


@router.post("/requests/{request_id}/cancel", response_model=RequestOut)
def cancel(
    request_id: uuid.UUID,
    tenant: Tenant = Depends(require("assets.request")),
    db: Session = Depends(get_db),
):
    return _request_out(db, [service.cancel(db, tenant, request_id)])[0]


@router.get("/assets/{asset_id}/files", response_model=list[FileOut])
def list_files(
    asset_id: uuid.UUID,
    tenant: Tenant = Depends(require("assets.read")),
    db: Session = Depends(get_db),
):
    service.visible(db, tenant, asset_id)
    return db.scalars(
        repo.scoped(AssetFile, tenant.id)
        .where(AssetFile.asset_id == asset_id, AssetFile.archived_at.is_(None))
        .order_by(AssetFile.created_at.desc())
    ).all()


@router.post("/assets/{asset_id}/files", response_model=FileOut, status_code=201)
def upload_file(
    asset_id: uuid.UUID,
    file: UploadFile = File(),
    tenant: Tenant = Depends(require("assets.manage")),
    db: Session = Depends(get_db),
):
    asset = service.lock(db, tenant.id, asset_id)
    if asset.archived_at:
        raise conflict("asset_closed", "Asset is archived")
    content = _read_limited(file, MAX_UPLOAD)
    detected = detect(content)
    if detected is None:
        raise AppError(400, "unsupported_file", "Allowed: JPEG, PNG, WEBP, PDF")
    content_type, kind = detected
    name = (file.filename or "file").replace("\\", "/").rsplit("/", 1)[-1]
    row = AssetFile(
        organization_id=tenant.id,
        asset_id=asset.id,
        kind=kind,
        filename="".join(c for c in name if c.isprintable())[-200:] or "file",
        content_type=content_type,
        size=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
        storage_key=get_storage().save(tenant.id, content),
        uploaded_by=tenant.user.id,
    )
    db.add(row)
    service.record_event(db, asset, "file_added", tenant.user.id, {"file": [None, row.filename]})
    db.commit()
    return row


def _file(db: Session, tenant: Tenant, asset_id, file_id) -> AssetFile:
    service.visible(db, tenant, asset_id)
    row = repo.get_or_404(db, AssetFile, tenant.id, file_id)
    if row.asset_id != asset_id or row.archived_at:
        raise AppError(404, "not_found", "Resource not found")
    return row


@router.get("/assets/{asset_id}/files/{file_id}")
def download_file(
    asset_id: uuid.UUID,
    file_id: uuid.UUID,
    tenant: Tenant = Depends(require("assets.read")),
    db: Session = Depends(get_db),
):
    row = _file(db, tenant, asset_id, file_id)
    return Response(
        get_storage().read(row.storage_key),
        media_type=row.content_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(row.filename)}"},
    )


@router.delete("/assets/{asset_id}/files/{file_id}", status_code=204)
def archive_file(
    asset_id: uuid.UUID,
    file_id: uuid.UUID,
    tenant: Tenant = Depends(require("assets.manage")),
    db: Session = Depends(get_db),
):
    """Hides the file; the content stays for audit purposes."""
    row = _file(db, tenant, asset_id, file_id)
    asset = service.lock(db, tenant.id, asset_id)
    row.archived_at = security.now()
    service.record_event(db, asset, "file_removed", tenant.user.id, {"file": [row.filename, None]})
    db.commit()
