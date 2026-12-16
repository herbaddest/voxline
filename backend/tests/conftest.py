import os

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://voxline:voxline@localhost:5432/voxline_test")
os.environ["PALPLUSS_API_KEY"] = "pp_test_voxline"
os.environ["PALPLUSS_CALLBACK_URL"] = "https://voxline.test/api/payments/palpluss/webhook"
os.environ["PALPLUSS_MAX_STK_KES"] = "10000000"   # big test packs; the real limit is tested on its own
os.environ["PALPLUSS_WEBHOOK_SECRET"] = ""
os.environ["HOUSEKEEPING_INTERVAL_SECONDS"] = "0"

import base64  # noqa: E402
import hashlib  # noqa: E402
import hmac  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402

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
from services import palpluss_service  # noqa: E402
from services.palpluss_service import PalplussClient, get_client  # noqa: E402

security.RATE_LIMITED.update({"/api/auth/login": (10_000, 60), "/api/auth/register": (10_000, 60),
                              "/api/payments/palpluss/stk/topup": (10_000, 60), "/api/payments/palpluss/stk/order": (10_000, 60)})

API_KEY = "pp_test_voxline"
BASIC = "Basic " + base64.b64encode(f"{API_KEY}:".encode()).decode()


class FakePalpluss:
    """In-memory stand-in for the Palpluss API (shapes from docs.palpluss.com / openapi.yaml)."""

    def __init__(self):
        self.transactions: dict[str, dict] = {}     # by transactionId
        self.stk_requests: list[dict] = []
        self.get_calls = 0
        self.next_error: tuple[int, str] | None = None   # (http status, specific code) for the next STK request
        self.network_error = False
        self.livemode: bool | None = None                 # None = live key (no livemode field), False = test key
        self.receipt_in_get = False                       # GET /transactions/{id} documents no receipt field

    def _envelope(self, data: dict) -> httpx.Response:
        return httpx.Response(200, json={"success": True, "data": data, "requestId": str(uuid.uuid4())})

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == BASIC
        path = request.url.path
        assert path.startswith("/v1/")
        if request.method == "POST" and path == "/v1/payments/stk":
            if self.network_error:
                raise httpx.ConnectTimeout("simulated timeout", request=request)
            body = json.loads(request.content)
            self.stk_requests.append(body)
            assert set(body) <= {"amount", "phone", "accountReference", "transactionDesc", "callbackUrl", "channelId"}
            assert isinstance(body["amount"], int) and body["amount"] >= 1
            assert len(body["accountReference"]) <= 12 and len(body["transactionDesc"]) <= 13
            assert body["callbackUrl"].startswith("https://")
            if self.next_error:
                code_status, code = self.next_error
                self.next_error = None
                details = {"retryAfterSeconds": 41} if code_status == 429 else {}
                return httpx.Response(code_status, json={"success": False, "requestId": "req-1", "error": {
                    "message": f"HTTP {code_status}", "code": f"HTTP_{code_status}",
                    "details": {"message": code, "code": code, "details": details}}})
            tx_id = str(uuid.uuid4())
            tx = {"transactionId": tx_id, "tenantId": "t-1", "channelId": body.get("channelId"), "type": "STK",
                  "status": "PENDING", "amount": body["amount"], "currency": "KES", "phone": "254" + body["phone"][-9:],
                  "accountReference": body["accountReference"], "transactionDesc": body["transactionDesc"],
                  "provider": "m-pesa", "providerRequestId": "29115-1", "providerCheckoutId": f"ws_CO_{tx_id[:8]}",
                  "transactionFee": 2.5, "resultCode": "0", "resultDescription": "Success. Request accepted for processing",
                  "createdAt": "2026-11-29T08:00:00.000Z", "updatedAt": "2026-11-29T08:00:00.000Z"}
            if self.livemode is not None:
                tx["livemode"] = self.livemode
            self.transactions[tx_id] = tx
            return self._envelope(dict(tx))
        if request.method == "GET" and path.startswith("/v1/transactions/"):
            self.get_calls += 1
            tx = self.transactions.get(path.rsplit("/", 1)[1])
            if not tx:
                return httpx.Response(404, json={"success": False, "requestId": "req-2", "error": {
                    "message": "Not found", "code": "HTTP_404", "details": {"code": "NOT_FOUND"}}})
            out = {k: v for k, v in tx.items() if k not in ("transactionFee", "resultDescription", "mpesa_receipt")}
            out["resultDesc"] = tx.get("resultDesc")
            if self.receipt_in_get and tx.get("mpesa_receipt"):
                out["mpesaReceipt"] = tx["mpesa_receipt"]
            return self._envelope(out)
        return httpx.Response(404, json={"success": False, "error": {"message": "no route", "code": "HTTP_404"}})

    # ---- test helpers
    def by_ref(self, reference: str) -> dict:
        return next(t for t in self.transactions.values() if t["accountReference"] == reference)

    def settle(self, reference: str, status: str = "SUCCESS", result_code: str | None = None, **overrides) -> dict:
        tx = self.by_ref(reference)
        codes = {"SUCCESS": "0", "FAILED": "1", "CANCELLED": "1032", "EXPIRED": "1037", "PROCESSING": None, "PENDING": None}
        descs = {"SUCCESS": "The service request is processed successfully.", "FAILED": "The balance is insufficient for the transaction.",
                 "CANCELLED": "Request cancelled by user."}
        tx.update(status=status, resultCode=result_code if result_code is not None else codes.get(status),
                  resultDesc=descs.get(status), updatedAt="2026-11-29T08:01:30.000Z")
        if status == "SUCCESS":
            tx["mpesa_receipt"] = "TEST" + tx["transactionId"][:6].upper()
        tx.update(overrides)
        return tx

    def callback_body(self, reference: str, **overrides) -> bytes:
        """A callback exactly as in docs → Webhooks (snake_case)."""
        tx = self.by_ref(reference)
        status = overrides.pop("status", tx["status"])
        body = {"event": "transaction.updated", "event_type": f"transaction.{status.lower()}", "transaction": {
            "id": tx["transactionId"], "tenant_id": "t-1", "type": "STK", "status": status, "amount": tx["amount"],
            "currency": "KES", "phone_number": tx["phone"], "external_reference": tx["accountReference"],
            "provider": "m-pesa", "provider_request_id": tx["providerRequestId"], "provider_checkout_id": tx["providerCheckoutId"],
            "mpesa_receipt": tx.get("mpesa_receipt"), "result_code": tx.get("resultCode"), "result_desc": tx.get("resultDesc"),
            "created_at": tx["createdAt"], "updated_at": tx["updatedAt"]}}
        body["transaction"].update(overrides)
        return json.dumps(body).encode()


def sign(body: bytes, secret: str, msg_id: str = "msg_1", ts: int | None = None) -> dict:
    """Standard Webhooks headers, computed as in docs → Webhook signing."""
    ts = int(time.time()) if ts is None else ts
    key = base64.b64decode(secret.removeprefix("whsec_"))
    sig = base64.b64encode(hmac.new(key, f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()).decode()
    return {"webhook-id": msg_id, "webhook-timestamp": str(ts), "webhook-signature": f"v1,{sig}",
            "content-type": "application/json"}


@pytest.fixture()
def palpluss(monkeypatch):
    fake = FakePalpluss()
    monkeypatch.setattr(palpluss_service, "POLL_MIN_INTERVAL", 0)
    monkeypatch.setattr(palpluss_service, "DOUBLE_SUBMIT_WINDOW", 0)
    app.dependency_overrides[get_client] = lambda: PalplussClient(api_key=API_KEY, base_url="https://api.palpluss.com/v1",
                                                                   channel_id="", transport=httpx.MockTransport(fake.handler))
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


def credit_wallet(c: TestClient, palpluss: FakePalpluss, usd_major: int, phone: str = "0712345678"):
    """Buy `usd_major` dollars of credits through the (fake) Palpluss M-Pesa flow."""
    r = c.post("/api/payments/palpluss/stk/topup", json={"pack_id": pack_id(usd_major), "phone": phone})
    assert r.status_code == 201, r.text
    ref = r.json()["reference"]
    palpluss.settle(ref)
    r = c.get(f"/api/payments/palpluss/transactions/{ref}")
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
