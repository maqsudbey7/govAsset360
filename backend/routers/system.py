import logging

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from config import get_settings
from database import get_db
from utils.errors import AppError

router = APIRouter(tags=["system"])


@router.get("/health/live")
def live():
    return {"status": "ok"}


@router.get("/health/ready")
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logging.getLogger("govasset.health").exception("Database check failed")
        raise AppError(503, "database_unavailable", "Database unavailable") from None
    return {"status": "ok", "database": "ok"}


@router.get("/meta")
def meta():
    return {"name": "GovAsset 360", "environment": get_settings().environment}
