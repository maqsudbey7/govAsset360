import io

import pytest
from conftest import Api
from openpyxl import load_workbook
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from database import SessionLocal
from models import AssetCategory, AssetEvent, Building, Employee, Room


class Registry:
    def __init__(self, tenant):
        self.tenant = tenant
        with SessionLocal() as db:
            org = tenant.id
            self.category = db.scalar(
                select(AssetCategory.id).where(AssetCategory.organization_id == org, AssetCategory.code == "IT")
            )
            building = Building(organization_id=org, name="Block A", code="A")
            db.add(building)
            db.flush()
            room = Room(organization_id=org, building_id=building.id, floor=1, name="Office", code="101")
            employee = Employee(organization_id=org, code="E1", name="Aziz Karimov")
            db.add_all([room, employee])
            db.commit()
            self.building, self.room, self.employee = building.id, room.id, employee.id
        self.admin = tenant.api()
        self.approver = tenant.api("director")

    def body(self, number="INV-1", **extra):
        return {"inventory_number": number, "name": "Laptop", "category_id": str(self.category), **extra}

    def asset(self, number="INV-1", **extra):
        response = self.admin.post(f"{self.tenant.url}/assets", json=self.body(number, **extra))
        assert response.status_code == 201, response.text
        return response.json()

    def request(self, asset, kind, **extra):
        return self.admin.post(
            f"{self.tenant.url}/assets/{asset['id']}/requests", json={"kind": kind, "reason": "Needed", **extra}
        )

    def decide(self, request, approve=True, api=None):
        return (api or self.approver).post(
            f"{self.tenant.url}/requests/{request['id']}/decision", json={"approve": approve}
        )

    def get(self, asset):
        return self.admin.get(f"{self.tenant.url}/assets/{asset['id']}").json()


@pytest.fixture
def reg(tenant):
    return Registry(tenant)


def test_register_update_and_history(reg):
    asset = reg.asset(acquisition_value="1500.50", room_id=str(reg.room))
    assert (asset["status"], asset["currency"], asset["building_name"], asset["floor"]) == (
        "IN_STORAGE",
        "UZS",
        "Block A",
        1,
    )
    url = f"{reg.tenant.url}/assets/{asset['id']}"
    assert reg.admin.patch(url, json={"name": "Workstation"}).json()["name"] == "Workstation"
    kinds = [e["kind"] for e in reg.admin.get(f"{url}/history").json()]
    assert kinds == ["updated", "registered"]


@pytest.mark.parametrize("field", ["status", "employee_id", "department_id", "room_id"])
def test_controlled_fields_cannot_be_patched(reg, field):
    asset = reg.asset()
    value = "MISSING" if field == "status" else str(reg.employee)
    assert reg.admin.patch(f"{reg.tenant.url}/assets/{asset['id']}", json={field: value}).status_code == 422


def test_duplicates_are_detected(reg):
    reg.asset("INV-1", serial_number="SN1")
    url = f"{reg.tenant.url}/assets"
    assert reg.admin.post(url, json=reg.body("inv-1")).status_code == 409
    assert reg.admin.post(url, json=reg.body("INV-2", serial_number="sn1")).status_code == 409
    allowed = reg.body("INV-2", serial_number="SN1", allow_duplicate_serial=True)
    assert reg.admin.post(url, json=allowed).status_code == 201


def test_assignment_needs_a_second_person(reg):
    asset = reg.asset()
    request = reg.request(asset, "assign", employee_id=str(reg.employee)).json()
    assert reg.get(asset)["employee_id"] is None
    assert reg.decide(request, api=reg.admin).status_code == 403
    assert reg.decide(request).status_code == 200
    after = reg.get(asset)
    assert (after["employee_name"], after["status"]) == ("Aziz Karimov", "IN_USE")
    assert reg.decide(request).status_code == 409


def test_transfer_holds_status_and_rejection_restores_it(reg):
    asset = reg.asset()
    request = reg.request(asset, "transfer", department_id=str(reg.tenant.department_id)).json()
    assert reg.get(asset)["status"] == "TRANSFER_PENDING"
    assert reg.request(asset, "status", status="MISSING").status_code == 409  # one pending at a time
    reg.decide(request, approve=False)
    after = reg.get(asset)
    assert (after["status"], after["department_id"]) == ("IN_STORAGE", None)
    request = reg.request(asset, "transfer", department_id=str(reg.tenant.department_id)).json()
    reg.decide(request)
    assert reg.get(asset)["department_name"] == "Finance"


def test_disposal_requires_decommissioning_first(reg):
    asset = reg.asset()
    assert reg.request(asset, "dispose").status_code == 409
    reg.decide(reg.request(asset, "decommission").json())
    reg.decide(reg.request(asset, "dispose").json())
    assert reg.get(asset)["status"] == "DISPOSED"
    assert reg.admin.patch(f"{reg.tenant.url}/assets/{asset['id']}", json={"name": "Again"}).status_code == 409


def test_archive_keeps_the_record(reg):
    asset = reg.asset()
    url = f"{reg.tenant.url}/assets"
    assert reg.admin.delete(f"{url}/{asset['id']}").status_code == 405
    assert reg.admin.post(f"{url}/{asset['id']}/archive", json={"reason": "Entered twice"}).status_code == 200
    assert reg.admin.get(url).json()["total"] == 0
    assert reg.admin.get(url, params={"archived": True}).json()["total"] == 1


def test_search_and_filters(reg):
    reg.asset("AA-1", manufacturer="Acme")
    reg.asset("BB-2", room_id=str(reg.room))
    url = f"{reg.tenant.url}/assets"
    assert reg.admin.get(url, params={"q": "acm"}).json()["total"] == 1
    assert reg.admin.get(url, params={"building_id": str(reg.building)}).json()["total"] == 1
    assert reg.admin.get(url, params={"q": "%"}).json()["total"] == 0


def test_history_is_append_only(reg):
    reg.asset()
    with SessionLocal() as db:
        assert db.scalar(select(AssetEvent.id).limit(1))
    for statement in ("UPDATE asset_events SET kind = 'x'", "DELETE FROM asset_events"):
        with SessionLocal() as db, pytest.raises(DBAPIError):
            db.execute(text(statement))


def test_other_tenants_cannot_see_or_reference_assets(reg, other):
    asset = reg.asset()
    stranger = other.api()
    for path in ("", "/history", "/files"):
        assert stranger.get(f"{reg.tenant.url}/assets/{asset['id']}{path}").status_code == 404
        assert stranger.get(f"{other.url}/assets/{asset['id']}{path}").status_code == 404
    theirs = Registry(other)
    mine = f"{reg.tenant.url}/assets"
    assert reg.admin.post(mine, json=reg.body("X-1", category_id=str(theirs.category))).status_code == 404
    assert reg.admin.post(mine, json=reg.body("X-2", room_id=str(theirs.room))).status_code == 404
    assert reg.request(asset, "assign", employee_id=str(theirs.employee)).status_code == 404


def test_read_only_user_cannot_change_assets(reg):
    asset = reg.asset()
    viewer: Api = reg.tenant.api("read_only")
    url = f"{reg.tenant.url}/assets"
    assert viewer.get(url).status_code == 200
    assert viewer.post(url, json=reg.body("Z")).status_code == 403
    assert viewer.get(f"{url}/export").status_code == 403
    assert viewer.post(f"{url}/{asset['id']}/requests", json={"kind": "unassign", "reason": "abc"}).status_code == 403


def test_export_neutralises_formulas(reg):
    reg.asset(name="=1+1")
    url = f"{reg.tenant.url}/assets/export"
    assert "'=1+1" in reg.admin.get(url).content.decode("utf-8-sig")
    sheet = load_workbook(io.BytesIO(reg.admin.get(url, params={"format": "xlsx"}).content)).active
    assert sheet["B2"].value == "'=1+1"


def test_import_is_previewed_then_all_or_nothing(reg):
    url = f"{reg.tenant.url}/assets/import"

    def send(rows, dry_run):
        content = ("inventory_number,name,category_code,building_code,room_code\n" + rows).encode()
        return reg.admin.post(url, params={"dry_run": dry_run}, files={"file": ("a.csv", content)}).json()

    def total():
        return reg.admin.get(f"{reg.tenant.url}/assets").json()["total"]

    good = "I-1,Chair,IT,A,101\nI-2,Desk,IT,,\n"
    assert send(good, True) == {"rows": 2, "created": 0, "dry_run": True, "errors": []}
    assert total() == 0
    bad = send(good + "I-1,Again,IT,,\nI-3,Lamp,NOPE,,\n", False)
    assert {(e["row"], e["code"]) for e in bad["errors"]} == {(4, "inventory_number_taken"), (5, "unknown_code")}
    assert total() == 0
    assert send(good, False)["created"] == 2 and total() == 2


def test_file_upload_is_checked_by_content(reg):
    asset = reg.asset()
    url = f"{reg.tenant.url}/assets/{asset['id']}/files"
    fake = reg.admin.post(url, files={"file": ("photo.png", b"<script>alert(1)</script>", "image/png")})
    assert fake.status_code == 400
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    saved = reg.admin.post(url, files={"file": ("../../evil.png", png)}).json()
    assert (saved["kind"], saved["filename"]) == ("photo", "evil.png")
    download = reg.admin.get(f"{url}/{saved['id']}")
    assert download.content == png and "attachment" in download.headers["content-disposition"]
    assert reg.admin.delete(f"{url}/{saved['id']}").status_code == 204
    assert reg.admin.get(url).json() == []


def test_dashboard_reports_real_asset_totals(reg):
    reg.asset("D-1", acquisition_value="100", currency="UZS")
    reg.asset("D-2", acquisition_value="5", currency="USD")
    data = reg.admin.get(f"{reg.tenant.url}/dashboard").json()["assets"]
    assert data["total"] == 2 and data["without_responsible"] == 2
    assert data["values"] == [{"currency": "USD", "total": "5.00"}, {"currency": "UZS", "total": "100.00"}]
