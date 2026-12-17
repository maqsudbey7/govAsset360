"""Tests run against a real PostgreSQL database that is dropped and re-migrated.

Set TEST_DATABASE_URL to a disposable database whose name ends in "_test".
"""

import os
import tempfile
import uuid
from pathlib import Path

import pytest

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
if not TEST_URL.rsplit("/", 1)[-1].split("?")[0].endswith("_test"):
    pytest.exit("Set TEST_DATABASE_URL to a disposable database ending in _test", returncode=2)

os.environ.update(
    ENVIRONMENT="test",
    DATABASE_URL=TEST_URL,
    JWT_SECRET="test-only-secret-" + "x" * 32,
    COOKIE_SECURE="false",
    REDIS_URL="",
    SMTP_HOST="",
    CORS_ORIGINS="",
    DEMO_SIMPLE_LOGINS="false",
    AI_ENABLED="false",
    ACCOUNTING_WEBHOOK_URL="",
    UPLOAD_DIR=tempfile.mkdtemp(prefix="govasset-test-"),
)

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select, text  # noqa: E402

from database import SessionLocal, engine  # noqa: E402
from main import app  # noqa: E402
from models import Branch, Department, Membership, Role, User  # noqa: E402
from services import organizations  # noqa: E402
from services.rate_limit import limiter  # noqa: E402
from utils import security  # noqa: E402

PASSWORD = "Test-password-123"
CSRF = {"X-GovAsset-Client": "web"}


@pytest.fixture(scope="session", autouse=True)
def schema():
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    command.upgrade(Config(str(Path(__file__).parent.parent / "alembic.ini")), "head")


@pytest.fixture(autouse=True)
def fresh_limits():
    limiter.reset()


class Api:
    """One signed-in user."""

    def __init__(self, email: str, password: str = PASSWORD):
        self.client = TestClient(app)
        response = self.client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        self.headers = {"Authorization": f"Bearer {response.json()['access_token']}"}

    def get(self, url, **kw):
        return self.client.get(f"/api/v1{url}", headers=self.headers, **kw)

    def post(self, url, **kw):
        return self.client.post(f"/api/v1{url}", headers=self.headers, **kw)

    def patch(self, url, **kw):
        return self.client.patch(f"/api/v1{url}", headers=self.headers, **kw)

    def delete(self, url, **kw):
        return self.client.delete(f"/api/v1{url}", headers=self.headers, **kw)


def make_user(db, *, platform: bool = False, **fields) -> User:
    user = User(
        email=f"u{uuid.uuid4().hex[:12]}@demo.example.com",
        full_name="Test User",
        password_hash=security.hash_password(PASSWORD),
        is_platform_admin=platform,
        **fields,
    )
    db.add(user)
    db.flush()
    return user


class Tenant:
    """A throwaway organization with one user per requested role."""

    def __init__(self):
        with SessionLocal() as db:
            org = organizations.create_organization(
                db,
                None,
                {
                    "name": "Test Org",
                    "slug": f"org-{uuid.uuid4().hex[:12]}",
                    "org_type": "university",
                    "settings": {},
                },
            )
            self.id = org.id
            self.roles = {r.code: r.id for r in db.scalars(select(Role).where(Role.organization_id == org.id))}
            branch = Branch(organization_id=org.id, name="Main", code="MAIN")
            department = Department(organization_id=org.id, name="Finance", code="FIN")
            db.add_all([branch, department])
            db.commit()
            self.branch_id, self.department_id = branch.id, department.id
        self.url = f"/organizations/{self.id}"

    def member(self, role: str = "org_admin") -> tuple[str, uuid.UUID]:
        with SessionLocal() as db:
            user = make_user(db)
            membership = Membership(organization_id=self.id, user_id=user.id, role_id=self.roles[role])
            db.add(membership)
            db.commit()
            return user.email, membership.id

    def api(self, role: str = "org_admin") -> Api:
        return Api(self.member(role)[0])


@pytest.fixture
def tenant() -> Tenant:
    return Tenant()


@pytest.fixture
def other() -> Tenant:
    return Tenant()


@pytest.fixture
def platform() -> Api:
    with SessionLocal() as db:
        email = make_user(db, platform=True).email
        db.commit()
    return Api(email)
