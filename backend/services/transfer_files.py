"""CSV/XLSX export and all-or-nothing import of assets."""

import csv
import io
import zipfile

from openpyxl import Workbook, load_workbook
from pydantic import ValidationError
from sqlalchemy.orm import Session

from dependencies import Tenant
from models import AssetCategory, Department, Room, Building
from repositories import tenant as repo
from schemas.asset import AssetCreate
from services import assets
from utils.errors import AppError

MAX_IMPORT_ROWS = 2000
MAX_EXPORT_ROWS = 20_000

IMPORT_COLUMNS = (
    "inventory_number",
    "name",
    "category_code",
    "department_code",
    "building_code",
    "room_code",
    "manufacturer",
    "model",
    "serial_number",
    "acquisition_date",
    "acquisition_value",
    "currency",
    "supplier",
    "warranty_until",
    "condition",
)
EXPORT_COLUMNS = (
    "inventory_number",
    "name",
    "category_name",
    "status",
    "condition",
    "department_name",
    "building_name",
    "floor",
    "room_name",
    "employee_name",
    "manufacturer",
    "model",
    "serial_number",
    "acquisition_date",
    "acquisition_value",
    "currency",
    "supplier",
    "warranty_until",
)


def _safe(value):
    """Stops spreadsheet programs from executing text as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return "" if value is None else value


def export(rows: list[dict], kind: str) -> bytes:
    table = [[_safe(row[c]) for c in EXPORT_COLUMNS] for row in rows]
    if kind == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(EXPORT_COLUMNS)
        writer.writerows(table)
        return buffer.getvalue().encode("utf-8-sig")
    book = Workbook()
    sheet = book.active
    sheet.title = "Assets"
    sheet.append(EXPORT_COLUMNS)
    for line in table:
        sheet.append(line)
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()


def _read(filename: str, content: bytes) -> list[dict]:
    try:
        if filename.lower().endswith(".csv"):
            rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))
        elif filename.lower().endswith(".xlsx"):
            with zipfile.ZipFile(io.BytesIO(content)) as archive:  # decompression-bomb guard
                if sum(i.file_size for i in archive.infolist()) > 30_000_000:
                    raise AppError(413, "file_too_large", "Spreadsheet is too large")
            book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            rows = []
            for line in book.active.iter_rows(values_only=True):
                rows.append(["" if v is None else v for v in line])
                if len(rows) > MAX_IMPORT_ROWS + 1:
                    break
        else:
            raise AppError(400, "unsupported_file", "Use a .csv or .xlsx file")
    except (UnicodeDecodeError, csv.Error, zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise AppError(400, "unsupported_file", "The file could not be read") from exc

    if not rows:
        raise AppError(400, "empty_file", "The file is empty")
    header = [str(h).strip().lower() for h in rows[0]]
    if not {"inventory_number", "name", "category_code"} <= set(header):
        raise AppError(400, "missing_columns", "Required: inventory_number, name, category_code")
    records = []
    for line in rows[1:]:
        record = {}
        for key, value in zip(header, line, strict=False):
            if key not in IMPORT_COLUMNS:
                continue
            if hasattr(value, "date"):  # Excel date cells arrive as datetimes
                value = value.date().isoformat()
            text = str(value).strip()
            if text:
                record[key] = text
        if record:
            records.append(record)
    if not records:
        raise AppError(400, "empty_file", "The file has no data rows")
    if len(records) > MAX_IMPORT_ROWS:
        raise AppError(413, "too_many_rows", f"At most {MAX_IMPORT_ROWS} rows")
    return records


def import_assets(db: Session, tenant: Tenant, filename: str, content: bytes, dry_run: bool) -> dict:
    records = _read(filename, content)
    codes = {
        "category_code": {c.code.lower(): c.id for c in db.scalars(repo.scoped(AssetCategory, tenant.id).where(AssetCategory.is_active))},
        "department_code": {d.code.lower(): d.id for d in db.scalars(repo.scoped(Department, tenant.id).where(Department.is_active))},
    }
    buildings = {b.id: b.code.lower() for b in db.scalars(repo.scoped(Building, tenant.id).where(Building.is_active))}
    rooms = {
        (buildings[r.building_id], r.code.lower()): r.id
        for r in db.scalars(repo.scoped(Room, tenant.id).where(Room.is_active))
        if r.building_id in buildings
    }

    errors: list[dict] = []
    created = 0
    savepoint = db.begin_nested()
    for number, record in enumerate(records, start=2):
        failed = []
        data = dict(record)
        for column, target in (("category_code", "category_id"), ("department_code", "department_id")):
            code = data.pop(column, None)
            if code:
                if code.lower() in codes[column]:
                    data[target] = codes[column][code.lower()]
                else:
                    failed.append((column, "unknown_code"))
        building, room = data.pop("building_code", None), data.pop("room_code", None)
        if building or room:
            key = ((building or "").lower(), (room or "").lower())
            if key in rooms:
                data["room_id"] = rooms[key]
            else:
                failed.append(("room_code", "unknown_code"))
        if "condition" in data:
            data["condition"] = data["condition"].upper()
        if not failed:
            try:
                # register() also catches duplicates against rows earlier in this same file.
                assets.register(db, tenant, AssetCreate(**data).model_dump(), commit=False)
                created += 1
            except ValidationError as exc:
                failed += [(str(e["loc"][0]), "validation_error") for e in exc.errors()]
            except AppError as exc:
                failed.append(("inventory_number" if exc.code == "inventory_number_taken" else "serial_number", exc.code))
        errors += [{"row": number, "field": f, "code": c} for f, c in failed]

    if dry_run or errors:
        savepoint.rollback()
        db.rollback()
    else:
        savepoint.commit()
        db.commit()
    return {
        "rows": len(records),
        "created": 0 if dry_run or errors else created,
        "dry_run": dry_run,
        "errors": errors[:200],
    }
