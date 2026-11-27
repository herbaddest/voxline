import os

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://voxline:voxline@localhost:5432/voxline_test")
os.environ["PAYSTACK_SECRET_KEY"] = "sk_test_voxline"
os.environ["HOUSEKEEPING_INTERVAL_SECONDS"] = "0"

import json  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import models  # noqa: E402,F401
from core.config import settings  # noqa: E402
from database import Base, SessionLocal, engine  # noqa: E402
from main import app  # noqa: E402
from middleware import security  # noqa: E402
from models.number import Country, NumberStatus, PhoneNumber  # noqa: E402
from models.number_service import NumberService, NumberServicePrice  # noqa: E402
from models.user import User, UserRole  # noqa: E402
from services.paystack_service import PaystackClient, get_client  # noqa: E402

security.RATE_LIMITED.update({"/api/auth/login": (10_000, 60), "/api/auth/register": (10_000, 60)})


class FakePaystack:
    """In-memory stand-in for the Paystack API."""

    def __init__(self):
        self.transactions: dict[str, dict] = {}
        self.verify_calls = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer sk_test_voxline"
        if request.url.path == "/transaction/initialize":
            body = json.loads(request.content)
            self.transactions[body["reference"]] = {**body, "status": "abandoned"}
            return httpx.Response(200, json={"status": True, "data": {
                "authorization_url": f"https://checkout.paystack.com/{body['reference']}", "access_code": "ac_123",
                "reference": body["reference"]}})
        if request.url.path.startswith("/transaction/verify/"):
            self.verify_calls += 1
            ref = request.url.path.rsplit("/", 1)[1]
            tx = self.transactions.get(ref)
            if not tx:
                return httpx.Response(400, json={"status": False, "message": "Transaction reference not found"})
            return httpx.Response(200, json={"status": True, "data": {
                "id": 1001, "status": tx["status"], "reference": ref, "amount": tx.get("paid_amount", tx["amount"]),
                "currency": tx["currency"], "channel": "card", "paid_at": "2026-11-26T10:00:00Z", "gateway_response": "Approved"}})
        return httpx.Response(404, json={"status": False})

    def mark_paid(self, ref: str, amount: int | None = None):
        self.transactions[ref]["status"] = "success"
        if amount is not None:
            self.transactions[ref]["paid_amount"] = amount


@pytest.fixture()
def paystack():
    fake = FakePaystack()
    app.dependency_overrides[get_client] = lambda: PaystackClient(secret_key="sk_test_voxline", base_url="https://api.paystack.co",
                                                                   transport=httpx.MockTransport(fake.handler))
    yield fake
    app.dependency_overrides.pop(get_client, None)


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    ke = Country(name="Kenya", iso_code="KE", dial_code="+254")
    gb = Country(name="United Kingdom", iso_code="GB", dial_code="+44")
    db.add_all([ke, gb])
    db.flush()
    db.add_all([
        PhoneNumber(number="+254711000001", country_id=ke.id, voice_capable=True),   # SMS + voice
        PhoneNumber(number="+254711000002", country_id=ke.id),                       # SMS only
        PhoneNumber(number="+447700000001", country_id=gb.id),
        PhoneNumber(number="+447700000009", country_id=gb.id, status=NumberStatus.inactive),
    ])
    # Number services (USD cents): general $10 / $18 / $45; WhatsApp $5 / $9.50 / $24 with a GB activation
    # override of $6.50; Telegram not sold in Kenya.
    general = NumberService(slug="general", name="General use", is_general=True)
    wa = NumberService(slug="whatsapp", name="WhatsApp", match_keywords="whatsapp")
    tg = NumberService(slug="telegram", name="Telegram", match_keywords="telegram")
    db.add_all([general, wa, tg])
    db.flush()
    db.add_all([
        NumberServicePrice(service_id=general.id, activation_price=1000, rental_7d_price=1800, rental_30d_price=4500),
        NumberServicePrice(service_id=wa.id, activation_price=500, rental_7d_price=950, rental_30d_price=2400),
        NumberServicePrice(service_id=wa.id, country_id=gb.id, activation_price=650),
        NumberServicePrice(service_id=tg.id, activation_price=550, rental_7d_price=1000, rental_30d_price=2600),
        NumberServicePrice(service_id=tg.id, country_id=ke.id, is_active=False),
    ])
    db.commit()
    db.close()
    yield


def _client() -> TestClient:
    c = TestClient(app)
    c.headers["X-Requested-With"] = "voxline"
    return c


@pytest.fixture()
def client():
    return _client()


def register(c: TestClient, email="ann@example.com", password="secret@123", name="Ann Wanjiru"):
    r = c.post("/api/auth/register", json={"email": email, "password": password, "full_name": name})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture()
def user_client():
    c = _client()
    register(c)
    return c


@pytest.fixture()
def admin_client():
    c = _client()
    register(c, email="admin@example.com", name="Admin")
    db = SessionLocal()
    u = db.query(User).filter_by(email="admin@example.com").one()
    u.role = UserRole.admin
    db.commit()
    db.close()
    return c


def pack_id(usd_major: int) -> int:
    """ID of a credit pack worth `usd_major` dollars (created if needed)."""
    from models.credit_pack import CreditPack
    db = SessionLocal()
    pack = db.query(CreditPack).filter_by(credits=usd_major * 100).first()
    if pack is None:
        pack = CreditPack(credits=usd_major * 100)
        db.add(pack)
        db.commit()
    pid = pack.id
    db.close()
    return pid


def credit_wallet(c: TestClient, paystack: FakePaystack, usd_major: int):
    """Buy `usd_major` dollars of credits through the (fake) Paystack flow."""
    r = c.post("/api/payments/paystack/initialize", json={"pack_id": pack_id(usd_major)})
    assert r.status_code == 201, r.text
    ref = r.json()["reference"]
    paystack.mark_paid(ref)
    r = c.get(f"/api/payments/paystack/verify/{ref}")
    assert r.status_code == 200 and r.json()["status"] == "success", r.text
    return ref


def order_number(c: TestClient, service="whatsapp", country="KE", mode="activation", rental_days=None, delivery=None,
                 pay_now=True):
    body = {"service_type": "number", "number_service": service, "country": country, "mode": mode, "pay_now": pay_now}
    if rental_days:
        body["rental_days"] = rental_days
    if delivery:
        body["delivery"] = delivery
    return c.post("/api/orders", json=body)


def admin_order_id(admin: TestClient, reference: str) -> int:
    return next(o["id"] for o in admin.get("/api/admin/orders").json()["items"] if o["reference"] == reference)


def admin_number(admin: TestClient, number: str) -> dict:
    return next(n for n in admin.get("/api/admin/numbers?page_size=200").json()["items"] if n["number"] == number)
