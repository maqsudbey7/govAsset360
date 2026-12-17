from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from starlette.websockets import WebSocketDisconnect
from test_assets import Registry

from database import SessionLocal
from main import app
from models import Membership, Organization, StockMovement
from services import inventory, valuation


@pytest.fixture
def reg(tenant):
    return Registry(tenant)


def test_qr_is_signed_and_tenant_bound(reg, other):
    asset = reg.asset(room_id=str(reg.room))
    url = reg.tenant.url
    import uuid

    code = inventory.qr_code(uuid.UUID(asset["id"]))
    assert asset["name"] not in code and asset["inventory_number"] not in code
    assert reg.admin.get(f"{url}/lookup", params={"code": code}).json()["id"] == asset["id"]
    assert reg.admin.get(f"{url}/lookup", params={"code": code[:-1] + ("0" if code[-1] != "0" else "1")}).status_code == 400
    assert other.api().get(f"{other.url}/lookup", params={"code": code}).status_code == 404
    assert b"<svg" in reg.admin.get(f"{url}/assets/{asset['id']}/qr").content


def test_inventory_detects_discrepancies(reg):
    here = reg.asset("A-1", room_id=str(reg.room))
    reg.asset("A-2", room_id=str(reg.room))
    reg.asset("A-3")
    url = f"{reg.tenant.url}/inventory"
    session = reg.admin.post(url, json={"name": "Yearly"}).json()
    assert session["counts"] == {"PENDING": 3}
    scan = f"{url}/{session['id']}/scan"
    assert reg.admin.post(scan, json={"code": here["inventory_number"]}).json()["result"] == "OK"
    moved = reg.admin.post(scan, json={"code": "A-3", "actual_room_id": str(reg.room)})
    assert moved.json()["result"] == "MISPLACED"
    assert reg.admin.post(scan, json={"code": "NOPE"}).status_code == 404
    # A second person cannot silently overwrite a verification.
    second = reg.tenant.api("inventory_officer")
    assert second.post(scan, json={"code": "A-1", "missing": True}).status_code == 409
    done = reg.admin.post(f"{url}/{session['id']}/submit").json()
    assert done["counts"] == {"OK": 1, "MISPLACED": 1, "MISSING": 1}
    assert reg.admin.post(scan, json={"code": "A-1"}).status_code == 409
    assert reg.admin.post(f"{url}/{session['id']}/approve").status_code == 403  # creator
    assert reg.approver.post(f"{url}/{session['id']}/approve").status_code == 200
    kinds = [e["kind"] for e in reg.admin.get(f"{reg.tenant.url}/assets/{here['id']}/history").json()]
    assert "verified" in kinds


def test_offline_scan_never_overwrites_a_newer_one(reg):
    reg.asset("A-1")
    url = f"{reg.tenant.url}/inventory"
    session = reg.admin.post(url, json={"name": "Offline"}).json()
    scan = f"{url}/{session['id']}/scan"
    reg.admin.post(scan, json={"code": "A-1"})
    old = reg.admin.post(scan, json={"code": "A-1", "missing": True, "scanned_at": "2020-01-01T00:00:00Z"})
    assert old.json()["result"] == "OK"


def test_maintenance_workflow_with_parts_and_expense(reg):
    asset = reg.asset()
    url = reg.tenant.url
    engineer = reg.tenant.api("maintenance_engineer")
    with SessionLocal() as db:
        engineer_id = db.scalar(select(Membership.user_id).where(
            Membership.organization_id == reg.tenant.id, Membership.role_id == reg.tenant.roles["maintenance_engineer"]))
    store = reg.admin.post(f"{url}/warehouses", json={"code": "W", "name": "Store"}).json()
    item = reg.admin.post(f"{url}/stock-items", json={"code": "P", "name": "Drum", "min_level": "2"}).json()
    move = {"item_id": item["id"], "warehouse_id": store["id"]}
    assert reg.admin.post(f"{url}/stock/movements", json={**move, "kind": "RECEIPT", "quantity": "3"}).status_code == 204

    work = engineer.post(f"{url}/maintenance", json={"asset_id": asset["id"], "title": "Broken printer"}).json()
    status = f"{url}/maintenance/{work['id']}/status"
    assert engineer.post(status, json={"status": "COMPLETED"}).status_code == 409
    assert reg.admin.post(status, json={"status": "APPROVED"}).status_code == 200
    assert reg.admin.post(status, json={"status": "ASSIGNED"}).status_code == 422
    assert reg.admin.post(status, json={"status": "ASSIGNED", "assignee_id": str(engineer_id)}).status_code == 200
    assert engineer.post(status, json={"status": "IN_PROGRESS"}).status_code == 200
    assert reg.get(asset)["status"] == "UNDER_MAINTENANCE"
    issue = {**move, "kind": "ISSUE", "quantity": "1", "unit_cost": "100", "maintenance_id": work["id"]}
    assert reg.admin.post(f"{url}/stock/movements", json=issue).status_code == 204
    engineer.post(status, json={"status": "COMPLETED", "labor_cost": "50"})
    assert engineer.post(status, json={"status": "VERIFIED"}).status_code == 403
    assert reg.approver.post(status, json={"status": "VERIFIED"}).status_code == 200
    assert reg.get(asset)["status"] == "IN_STORAGE"
    expenses = reg.admin.get(f"{url}/expenses").json()["items"]
    assert [Decimal(e["amount"]) for e in expenses] == [Decimal("150")]
    detail = reg.admin.get(f"{url}/maintenance/{work['id']}").json()
    assert detail["parts"][0]["name"] == "Drum" and len(detail["log"]) == 6


def test_stock_never_goes_negative_and_history_is_protected(reg):
    url = reg.tenant.url
    first = reg.admin.post(f"{url}/warehouses", json={"code": "A", "name": "First"}).json()
    second = reg.admin.post(f"{url}/warehouses", json={"code": "B", "name": "Second"}).json()
    item = reg.admin.post(f"{url}/stock-items", json={"code": "X", "name": "Cable", "min_level": "5"}).json()
    move = {"item_id": item["id"], "warehouse_id": first["id"]}
    reg.admin.post(f"{url}/stock/movements", json={**move, "kind": "RECEIPT", "quantity": "10"})
    assert reg.admin.post(f"{url}/stock/movements", json={**move, "kind": "ISSUE", "quantity": "11"}).status_code == 409
    transfer = {**move, "kind": "TRANSFER", "quantity": "7", "target_warehouse_id": second["id"]}
    assert reg.admin.post(f"{url}/stock/movements", json=transfer).status_code == 204
    reg.admin.post(f"{url}/stock/movements", json={**move, "kind": "ADJUSTMENT", "quantity": "-3"})
    stock = {r["warehouse"]: Decimal(r["quantity"]) for r in reg.admin.get(f"{url}/stock").json()}
    assert stock == {"First": 0, "Second": 7}
    with SessionLocal() as db:
        assert db.scalar(select(StockMovement.id).limit(1))
    with SessionLocal() as db, pytest.raises(DBAPIError):
        db.execute(text("DELETE FROM stock_movements"))


def test_operations_are_tenant_isolated(reg, other):
    url = reg.tenant.url
    store = reg.admin.post(f"{url}/warehouses", json={"code": "A", "name": "First"}).json()
    stranger = other.api()
    for path in ("warehouses", "stock", "vehicles", "contracts", "expenses", "maintenance", "inventory", "audit"):
        assert stranger.get(f"{url}/{path}").status_code == 404, path
    assert stranger.patch(f"{other.url}/warehouses/{store['id']}", json={"name": "Mine"}).status_code == 404
    asset = reg.asset()
    foreign = {"asset_id": asset["id"], "title": "Not mine"}
    assert stranger.post(f"{other.url}/maintenance", json=foreign).status_code == 404


@pytest.mark.parametrize("path", ["warehouses", "contracts", "expenses", "audit", "reports/expenses"])
def test_read_only_user_is_kept_out(tenant, path):
    assert tenant.api("read_only").get(f"{tenant.url}/{path}").status_code == 403


def test_contract_needs_another_approver_and_then_locks(reg):
    url = f"{reg.tenant.url}/contracts"
    body = {"number": "C-1", "contract_type": "Service", "provider": "Demo", "start_date": "2026-01-01",
            "end_date": "2027-01-01", "amount": "100"}
    assert reg.admin.post(url, json={**body, "end_date": "2025-01-01"}).status_code == 422
    contract = reg.admin.post(url, json=body).json()
    assert reg.admin.post(f"{url}/{contract['id']}/approve").status_code == 403
    assert reg.approver.post(f"{url}/{contract['id']}/approve").json() == {"status": "APPROVED"}
    assert reg.admin.patch(f"{url}/{contract['id']}", json={"amount": "999"}).status_code == 409


def test_depreciation_is_applied_only_when_configured(reg):
    assert valuation.compute(Decimal("1200"), 12, "STRAIGHT_LINE", 60, Decimal(10), None) == Decimal("984.00")
    assert valuation.compute(Decimal("1000"), 12, "DECLINING", 60, Decimal(0), Decimal(20)) == Decimal("800.00")
    bought = str(date.today() - timedelta(days=400))
    asset = reg.asset(acquisition_value="1200", acquisition_date=bought)
    url = f"{reg.tenant.url}/assets/{asset['id']}/valuation"
    assert reg.admin.get(url).json()["method"] is None
    rule = {"category_id": str(reg.category), "method": "STRAIGHT_LINE", "useful_life_months": 60}
    assert reg.admin.post(f"{reg.tenant.url}/depreciation", json=rule).status_code == 201
    assert Decimal(reg.admin.get(url).json()["current_value"]) < 1200


def test_two_step_approval(reg):
    with SessionLocal() as db:
        organization = db.get_one(Organization, reg.tenant.id)
        organization.settings = {**organization.settings, "approval_levels": 2}
        db.commit()
    asset = reg.asset()
    request = reg.request(asset, "assign", employee_id=str(reg.employee)).json()
    first = reg.decide(request).json()
    assert (first["status"], first["approvals_done"], first["approvals_needed"]) == ("PENDING", 1, 2)
    assert reg.decide(request).status_code == 409  # same person again
    assert reg.decide(request, api=reg.tenant.api("asset_manager")).json()["status"] == "APPROVED"


def test_department_manager_sees_only_own_department(reg):
    reg.asset("IN-1", department_id=str(reg.tenant.department_id))
    outside = reg.asset("OUT-1")
    email, membership = reg.tenant.member("department_manager")
    reg.admin.patch(f"{reg.tenant.url}/members/{membership}", json={"department_id": str(reg.tenant.department_id)})
    from conftest import Api

    boss = Api(email)
    url = f"{reg.tenant.url}/assets"
    assert [a["inventory_number"] for a in boss.get(url).json()["items"]] == ["IN-1"]
    assert boss.get(f"{url}/{outside['id']}").status_code == 404
    assert boss.get(f"{url}/{outside['id']}/history").status_code == 404


def test_notifications_search_tasks_and_audit(reg):
    asset = reg.asset("FIND-ME")
    reg.request(asset, "assign", employee_id=str(reg.employee))
    url = reg.tenant.url
    inbox = reg.approver.get(f"{url}/notifications").json()
    assert inbox["unread"] == 1 and inbox["items"][0]["kind"] == "approval_needed"
    assert reg.approver.get(f"{url}/tasks").json() == [{"kind": "approvals", "count": 1, "link": "/approvals"}]
    reg.approver.post(f"{url}/notifications/read")
    assert reg.approver.get(f"{url}/notifications").json()["unread"] == 0
    assert reg.admin.get(f"{url}/search", params={"q": "find"}).json()[0]["subtitle"] == "FIND-ME"
    log = reg.approver.get(f"{url}/audit", params={"action": "asset.requested"}).json()
    assert log["total"] == 1
    assert "asset.requested" in reg.approver.get(f"{url}/audit/export").content.decode("utf-8-sig")
    for name in ("departments", "maintenance", "expenses", "inventory", "valuation"):
        assert reg.admin.get(f"{url}/reports/{name}").status_code == 200, name
        assert reg.admin.get(f"{url}/reports/{name}", params={"format": "xlsx"}).status_code == 200
    assert reg.admin.get(f"{url}/findings").status_code == 200
    assert reg.admin.get(f"{url}/dashboard").json()["operations"]["utilization_percent"] == 0


def test_websocket_requires_a_valid_token(tenant, other):
    admin = tenant.api()
    token = admin.headers["Authorization"].split()[1]
    client = TestClient(app)
    with client.websocket_connect(f"/api/v1{tenant.url}/ws") as socket:
        socket.send_text(token)
        assert socket.receive_json() == {"unread": 0}
    for url, value in ((tenant.url, "bad"), (other.url, token)):
        with client.websocket_connect(f"/api/v1{url}/ws") as socket:
            socket.send_text(value)
            with pytest.raises(WebSocketDisconnect):
                socket.receive_json()


def test_demo_reset_is_limited_to_demo_organizations(reg):
    assert reg.admin.post(f"{reg.tenant.url}/demo-reset").status_code == 403
    assert reg.approver.post(f"{reg.tenant.url}/demo-reset").status_code == 403
