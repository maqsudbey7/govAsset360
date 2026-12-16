import pytest
from conftest import Api
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from database import SessionLocal
from main import app
from models import AuditLog, Department, Membership
from permissions.catalog import DEFAULT_ROLES

READ_PATHS = ["", "/branches", "/departments", "/members", "/roles", "/dashboard"]


@pytest.mark.parametrize("path", READ_PATHS)
def test_anonymous_is_rejected(tenant, path):
    assert TestClient(app).get(f"/api/v1{tenant.url}{path}").status_code == 401


@pytest.mark.parametrize("path", READ_PATHS)
def test_cross_tenant_reads_are_denied(tenant, other, path):
    assert tenant.api().get(f"{other.url}{path}").status_code == 404


def test_cross_tenant_writes_are_denied(tenant, other):
    admin = tenant.api()
    assert admin.patch(other.url, json={"name": "Hijacked"}).status_code == 404
    assert admin.post(f"{other.url}/branches", json={"name": "Evil", "code": "E"}).status_code == 404
    assert (
        admin.patch(f"{other.url}/departments/{other.department_id}", json={"name": "Evil"}).status_code
        == 404
    )
    # Another tenant's id under my own organization URL is also invisible.
    assert (
        admin.patch(f"{tenant.url}/departments/{other.department_id}", json={"name": "Evil"}).status_code
        == 404
    )


def test_cross_tenant_references_are_denied(tenant, other):
    admin = tenant.api()
    for field, value in (("parent_id", other.department_id), ("branch_id", other.branch_id)):
        body = {"name": "Linked", "code": f"L-{field}", field: str(value)}
        assert admin.post(f"{tenant.url}/departments", json=body).status_code == 404
    _, membership_id = tenant.member("read_only")
    for body in ({"role_id": str(other.roles["read_only"])}, {"department_id": str(other.department_id)}):
        assert admin.patch(f"{tenant.url}/members/{membership_id}", json=body).status_code == 404


def test_database_itself_rejects_cross_tenant_reference(tenant, other):
    with SessionLocal() as db, pytest.raises(IntegrityError):
        db.add(
            Department(
                organization_id=tenant.id, name="Bad", code="BAD", branch_id=other.branch_id
            )
        )
        db.commit()


def test_organization_id_cannot_be_injected(tenant, other):
    body = {"name": "Injected", "code": "INJ", "organization_id": str(other.id)}
    assert tenant.api().post(f"{tenant.url}/branches", json=body).status_code == 422


def test_organization_list_only_shows_memberships(tenant, other):
    ids = [o["id"] for o in tenant.api().get("/organizations").json()]
    assert ids == [str(tenant.id)]


@pytest.mark.parametrize("role", list(DEFAULT_ROLES))
def test_role_matrix_is_enforced(tenant, role):
    api = tenant.api(role)
    granted = set(DEFAULT_ROLES[role][1])
    checks = {
        "branches.read": api.get(f"{tenant.url}/branches"),
        "users.read": api.get(f"{tenant.url}/members"),
        "roles.read": api.get(f"{tenant.url}/roles"),
        "branches.manage": api.post(f"{tenant.url}/branches", json={"name": "New", "code": "NEW"}),
        "organization.update": api.patch(tenant.url, json={"name": "Renamed"}),
    }
    for permission, response in checks.items():
        assert (response.status_code < 300) == (permission in granted), (role, permission)
        if permission not in granted:
            assert response.status_code == 403


def test_only_platform_admin_creates_organizations(tenant, platform):
    body = {"name": "Brand New", "slug": "brand-new", "org_type": "hospital"}
    assert tenant.api().post("/organizations", json=body).status_code == 403
    created = platform.post("/organizations", json=body)
    assert created.status_code == 201
    roles = platform.get(f"/organizations/{created.json()['id']}/roles").json()
    assert len(roles) == len(DEFAULT_ROLES)


def test_limited_user_manager_cannot_escalate(tenant):
    admin = tenant.api()
    role = admin.post(
        f"{tenant.url}/roles",
        json={"code": "hr", "name": "HR", "permissions": ["users.read", "users.manage", "roles.manage"]},
    ).json()
    email, membership_id = tenant.member("read_only")
    admin.patch(f"{tenant.url}/members/{membership_id}", json={"role_id": role["id"]})
    hr = Api(email)

    _, admin_membership = tenant.member("org_admin")
    assert hr.patch(f"{tenant.url}/members/{admin_membership}", json={"is_active": False}).status_code == 403
    new_admin = {
        "email": "sneaky@demo.example.com",
        "full_name": "Sneaky",
        "password": "Temporary-pass-1",
        "role_id": str(tenant.roles["org_admin"]),
    }
    assert hr.post(f"{tenant.url}/members", json=new_admin).status_code == 403
    assert hr.patch(f"{tenant.url}/members/{membership_id}", json={"is_active": False}).status_code == 403
    greedy = {"code": "greedy", "name": "Greedy", "permissions": ["organization.update"]}
    assert hr.post(f"{tenant.url}/roles", json=greedy).status_code == 403


def test_administrator_role_is_locked(tenant):
    url = f"{tenant.url}/roles/{tenant.roles['org_admin']}"
    assert tenant.api().patch(url, json={"permissions": []}).status_code == 403
    assert tenant.api().delete(url).status_code == 403


def test_last_administrator_cannot_be_removed(tenant, platform):
    _, membership_id = tenant.member("org_admin")
    response = platform.patch(f"{tenant.url}/members/{membership_id}", json={"is_active": False})
    assert response.status_code == 409


def test_permission_changes_apply_immediately(tenant):
    admin, viewer = tenant.api(), tenant.api("read_only")
    url = f"{tenant.url}/roles/{tenant.roles['read_only']}"
    assert viewer.get(f"{tenant.url}/branches").status_code == 200
    assert admin.patch(url, json={"permissions": []}).status_code == 200
    assert viewer.get(f"{tenant.url}/branches").status_code == 403


def test_deactivated_member_loses_access(tenant):
    email, membership_id = tenant.member("director")
    director = Api(email)
    tenant.api().patch(f"{tenant.url}/members/{membership_id}", json={"is_active": False})
    assert director.get(tenant.url).status_code == 404


def test_org_admin_cannot_attach_existing_account(tenant, other):
    email, _ = other.member("read_only")
    body = {
        "email": email,
        "full_name": "Poached",
        "password": "Temporary-pass-1",
        "role_id": str(tenant.roles["read_only"]),
    }
    assert tenant.api().post(f"{tenant.url}/members", json=body).status_code == 409


def test_department_cycle_and_archive_rules(tenant):
    admin = tenant.api()
    child = admin.post(
        f"{tenant.url}/departments",
        json={"name": "Child", "code": "CH", "parent_id": str(tenant.department_id)},
    ).json()
    parent = f"{tenant.url}/departments/{tenant.department_id}"
    assert admin.patch(parent, json={"parent_id": child["id"]}).status_code == 400
    assert admin.patch(parent, json={"is_active": False}).status_code == 409
    duplicate = {"name": "Duplicate", "code": "CH"}
    assert admin.post(f"{tenant.url}/departments", json=duplicate).status_code == 409


def test_dashboard_counts_come_from_the_database(tenant):
    admin = tenant.api()
    tenant.member("auditor")
    data = admin.get(f"{tenant.url}/dashboard").json()
    with SessionLocal() as db:
        members = len(db.scalars(select(Membership).where(Membership.organization_id == tenant.id)).all())
    assert (data["active_members"], data["departments"], data["branches"]) == (members, 1, 1)


def test_changes_are_audited_and_audit_is_append_only(tenant):
    admin = tenant.api()
    admin.post(f"{tenant.url}/branches", json={"name": "Audited", "code": "AUD"})
    with SessionLocal() as db:
        entry = db.scalar(
            select(AuditLog).where(
                AuditLog.organization_id == tenant.id, AuditLog.action == "branch.created"
            )
        )
    assert entry.actor_id and entry.after["code"] == "AUD" and entry.request_meta["request_id"]
    for statement in ("UPDATE audit_logs SET action = 'x'", "DELETE FROM audit_logs", "TRUNCATE audit_logs"):
        with SessionLocal() as db, pytest.raises(DBAPIError):
            db.execute(text(statement))


def test_health():
    assert TestClient(app).get("/api/v1/health/ready").json() == {"status": "ok", "database": "ok"}
