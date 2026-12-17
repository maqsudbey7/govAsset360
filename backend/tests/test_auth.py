from conftest import CSRF, PASSWORD, Api, make_user
from fastapi.testclient import TestClient

from database import SessionLocal
from main import app
from models import User
from services import auth as auth_service

LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"


def _email() -> str:
    with SessionLocal() as db:
        email = make_user(db).email
        db.commit()
    return email


def test_password_is_stored_with_argon2():
    email = _email()
    with SessionLocal() as db:
        user = db.query(User).filter_by(email=email).one()
    assert user.password_hash.startswith("$argon2id$")


def test_login_sets_httponly_cookie_and_returns_token():
    client = TestClient(app)
    response = client.post(LOGIN, json={"email": _email(), "password": PASSWORD})
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert "refresh" not in response.json()


def test_unknown_email_and_wrong_password_look_identical():
    client = TestClient(app)
    wrong = client.post(LOGIN, json={"email": _email(), "password": "nope"})
    unknown = client.post(LOGIN, json={"email": "nobody@demo.example.com", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_account_locks_after_repeated_failures():
    client, email = TestClient(app), _email()
    for _ in range(5):
        client.post(LOGIN, json={"email": email, "password": "wrong"})
    response = client.post(LOGIN, json={"email": email, "password": PASSWORD})
    assert response.status_code == 401


def test_login_is_rate_limited():
    client = TestClient(app)
    codes = [
        client.post(LOGIN, json={"email": "x@demo.example.com", "password": "x"}).status_code
        for _ in range(21)
    ]
    assert codes[-1] == 429


def test_refresh_rotates_and_reuse_revokes_the_session():
    api = Api(_email())
    old = api.client.cookies.get("govasset_refresh")
    assert api.client.post(REFRESH, headers=CSRF).status_code == 200
    assert api.client.cookies.get("govasset_refresh") != old

    attacker = TestClient(app)
    attacker.cookies.set("govasset_refresh", old)
    assert attacker.post(REFRESH, headers=CSRF).status_code == 401
    # The legitimate session is now dead too, including its access token.
    assert api.client.post(REFRESH, headers=CSRF).status_code == 401
    assert api.get("/auth/me").status_code == 401


def test_refresh_requires_client_header():
    api = Api(_email())
    assert api.client.post(REFRESH).status_code == 403


def test_logout_revokes_access_token_immediately():
    api = Api(_email())
    assert api.client.post("/api/v1/auth/logout", headers=CSRF).status_code == 204
    assert api.get("/auth/me").status_code == 401


def test_revoke_other_session():
    email = _email()
    first, second = Api(email), Api(email)
    others = [s for s in first.get("/auth/sessions").json() if not s["current"]]
    assert len(others) == 1
    assert first.delete(f"/auth/sessions/{others[0]['id']}").status_code == 204
    assert second.get("/auth/me").status_code == 401


def test_cannot_revoke_another_users_session():
    mine, theirs = Api(_email()), Api(_email())
    session_id = theirs.get("/auth/sessions").json()[0]["id"]
    assert mine.delete(f"/auth/sessions/{session_id}").status_code == 404


def test_password_reset_is_single_use_and_ends_sessions():
    email = _email()
    api = Api(email)
    with SessionLocal() as db:
        _, link = auth_service.request_password_reset(db, email)
    token = link.split("#token=")[1]
    body = {"token": token, "new_password": "Another-password-9"}
    client = TestClient(app)
    assert client.post("/api/v1/auth/reset-password", json=body).status_code == 204
    assert client.post("/api/v1/auth/reset-password", json=body).status_code == 400
    assert api.get("/auth/me").status_code == 401
    Api(email, "Another-password-9")


def test_forgot_password_does_not_reveal_accounts():
    client = TestClient(app)
    for email in (_email(), "nobody@demo.example.com"):
        response = client.post("/api/v1/auth/forgot-password", json={"email": email})
        assert (response.status_code, response.json()) == (202, {"status": "accepted"})


def test_forced_password_change_blocks_tenant_data(tenant):
    admin = tenant.api()
    body = {
        "email": "newcomer@demo.example.com",
        "full_name": "New Comer",
        "password": "Temporary-pass-1",
        "role_id": str(tenant.roles["read_only"]),
    }
    assert admin.post(f"{tenant.url}/members", json=body).status_code == 201
    newcomer = Api("newcomer@demo.example.com", "Temporary-pass-1")
    blocked = newcomer.get(tenant.url)
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "password_change_required"
    change = {"current_password": "Temporary-pass-1", "new_password": "My-own-password-2"}
    assert newcomer.post("/auth/change-password", json=change).status_code == 204
    assert newcomer.get(tenant.url).status_code == 200


def test_validation_errors_do_not_echo_secrets():
    api = Api(_email())
    secret = "short-secret"[:8]
    response = api.post("/auth/change-password", json={"current_password": PASSWORD, "new_password": secret})
    assert response.status_code == 422
    assert secret not in response.text


def test_short_demo_logins_only_when_enabled(monkeypatch):
    from config import get_settings
    from utils import demo_logins

    settings = get_settings()
    monkeypatch.setattr(settings, "demo_simple_logins", False)
    assert demo_logins.resolve("admin") == "admin"
    monkeypatch.setattr(settings, "demo_simple_logins", True)
    assert demo_logins.resolve("Admin") == "admin@demo.example.com"
    monkeypatch.setattr(settings, "environment", "production")
    assert demo_logins.resolve("admin") == "admin"
