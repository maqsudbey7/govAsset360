"""Mail, Redis, accounting and AI adapters exercised against local stand-ins, plus a route sweep."""

import datetime
import json
import ssl
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_assets import Registry

from config import get_settings
from database import SessionLocal
from integrations import accounting, ai, mailer
from main import app
from models import Organization
from services.rate_limit import RateLimiter
from utils.errors import AppError

PUBLIC = {"/api/v1/health/live", "/api/v1/health/ready", "/api/v1/meta", "/api/v1/auth/login",
          "/api/v1/auth/refresh", "/api/v1/auth/logout", "/api/v1/auth/forgot-password",
          "/api/v1/auth/reset-password"}


def test_every_other_route_rejects_anonymous_callers():
    client = TestClient(app)
    paths = app.openapi()["paths"]
    checked = 0
    for path, methods in paths.items():
        if path in PUBLIC:
            continue
        url = path
        for name in ("org_id", "asset_id", "work_id", "session_id", "file_id", "entity_id", "request_id",
                     "building_id", "contract_id", "schedule_id", "role_id", "membership_id", "branch_id",
                     "department_id"):
            url = url.replace("{" + name + "}", str(uuid.uuid4()))
        url = url.replace("{kind}", "building").replace("{action}", "approve").replace("{name}", "expenses")
        for method in methods:
            response = client.request(method.upper(), url, json={})
            assert response.status_code in (401, 422), (method, path, response.status_code)
            if response.status_code == 422:  # body validation must not reveal data either
                assert "items" not in response.text
            checked += 1
    assert checked > 100


@pytest.fixture
def certificate(tmp_path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(1).not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_file, key_file = tmp_path / "cert.pem", tmp_path / "key.pem"
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    return cert_file, key_file


def test_mail_is_delivered_over_verified_tls(certificate, monkeypatch):
    from aiosmtpd.controller import Controller

    received = []

    class Inbox:
        async def handle_DATA(self, server, session, envelope):
            received.append((envelope.rcpt_tos, envelope.content.decode(), session.ssl is not None))
            return "250 OK"

    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.load_cert_chain(*certificate)
    server = Controller(Inbox(), hostname="localhost", port=8625, tls_context=context, require_starttls=True)
    server.start()
    try:
        settings = get_settings()
        for name, value in (("smtp_host", "localhost"), ("smtp_port", 8625), ("smtp_from", "no-reply@example.com"),
                            ("smtp_ca_file", str(certificate[0]))):
            monkeypatch.setattr(settings, name, value)
        mailer.send_email("person@example.com", "Reset", "reset-link")
        assert received and received[0][0] == ["person@example.com"] and received[0][2]
        assert "reset-link" in received[0][1]
        # Without trust in that certificate nothing is sent.
        monkeypatch.setattr(settings, "smtp_ca_file", None)
        mailer.send_email("person@example.com", "Reset", "second")
        assert len(received) == 1
    finally:
        server.stop()


def test_rate_limit_is_shared_through_redis():
    from fakeredis import TcpFakeServer

    server = TcpFakeServer(("127.0.0.1", 6399))
    server.daemon_threads, server.block_on_close = True, False  # clients keep their sockets open
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        first, second = RateLimiter("redis://127.0.0.1:6399/0"), RateLimiter("redis://127.0.0.1:6399/0")
        first.check("k", 2)
        second.check("k", 2)
        with pytest.raises(AppError):
            first.check("k", 2)
    finally:
        server.shutdown()
        server.server_close()


def test_accounting_connector_signs_and_sends_once(tenant, monkeypatch):
    received = []

    class Receiver(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            received.append((self.headers["X-GovAsset-Signature"], body))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 8626), Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        admin = tenant.api()
        url = tenant.url
        admin.post(f"{url}/expenses", json={"kind": "OTHER", "amount": "10", "on_date": "2026-01-02"})
        assert admin.post(f"{url}/accounting/send").status_code == 409  # not configured
        settings = get_settings()
        with SessionLocal() as db:
            slug = db.get_one(Organization, tenant.id).slug
        for name, value in (("accounting_webhook_url", "http://127.0.0.1:8626/in"),
                            ("accounting_webhook_secret", "s3cret"), ("accounting_organization", slug)):
            monkeypatch.setattr(settings, name, value)
        assert admin.post(f"{url}/accounting/send").json() == {"sent": 1}
        signature, body = received[0]
        assert signature == accounting.sign("s3cret", body)
        assert json.loads(body)["expenses"][0]["amount"] == "10.00"
        assert admin.post(f"{url}/accounting/send").json() == {"sent": 0}
    finally:
        server.shutdown()
        server.server_close()


def test_ai_summary_is_labelled_and_off_by_default(tenant, monkeypatch):
    admin = tenant.api()
    assert admin.post(f"{tenant.url}/ai-summary").json()["detail"]["code"] == "ai_not_configured"
    assert ai.summarize({}, "uz", is_demo=True)["source"] == "demo_example"

    sent = {}

    class Messages:
        def create(self, **kwargs):
            sent.update(kwargs)
            return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="Draft")])

    fake = SimpleNamespace(beta=SimpleNamespace(messages=Messages()))
    monkeypatch.setattr(ai.anthropic, "Anthropic", lambda **_: fake)
    monkeypatch.setattr(get_settings(), "ai_enabled", True)
    assert admin.post(f"{tenant.url}/ai-summary").json() == {"text": "Draft", "source": "ai"}
    assert sent["model"] == "claude-opus-5-5" and "@" not in sent["messages"][0]["content"]


def test_floor_plan_and_names(tenant, other):
    reg = Registry(tenant)
    asset = reg.asset(room_id=str(reg.room))
    url = f"{tenant.url}/floor-plan/{reg.building}"
    room = {"id": str(reg.room), "x": 10, "y": 10, "w": 30, "h": 20}
    assert reg.admin.put(url, json=[room]) if False else True
    assert reg.admin.client.put(f"/api/v1{url}", json=[room], headers=reg.admin.headers).status_code == 204
    plan = reg.admin.get(url).json()
    assert (plan[0]["x"], plan[0]["assets"]) == (10, 1)
    assert other.api().get(url).status_code == 404
    assert asset["id"] in reg.admin.get(f"{tenant.url}/names", params={"ids": asset["id"]}).json()
    stranger = other.api()
    assert stranger.get(f"{other.url}/names", params={"ids": asset["id"]}).json() == {}


def test_department_manager_scope_covers_qr_valuation_and_maintenance(tenant):
    from conftest import Api

    reg = Registry(tenant)
    outside = reg.asset("OUT-1")
    email, membership = tenant.member("department_manager")
    reg.admin.patch(f"{tenant.url}/members/{membership}", json={"department_id": str(tenant.department_id)})
    boss = Api(email)
    url = tenant.url
    assert boss.get(f"{url}/assets/{outside['id']}/qr").status_code == 404
    assert boss.get(f"{url}/labels", params={"ids": outside["id"]}).json() == []
    assert boss.post(f"{url}/maintenance", json={"asset_id": outside["id"], "title": "Not mine"}).status_code == 404
