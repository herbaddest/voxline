import hashlib
import hmac
import json

from services import pricing
from decimal import Decimal

from tests.conftest import pack_id, _client, admin_number, admin_order_id, credit_wallet, order_number, register


# ---------------------------------------------------------------- auth
def test_register_login_logout(client):
    register(client)
    assert client.get("/api/auth/me").json()["email"] == "ann@example.com"
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
    r = client.post("/api/auth/login", json={"email": "ANN@example.com", "password": "secret@123"})
    assert r.status_code == 200
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/login", json={"email": "ann@example.com", "password": "wrong999"}).status_code == 401


def test_duplicate_and_weak_password(client):
    register(client)
    assert client.post("/api/auth/register", json={"email": "ann@example.com", "password": "secret@123", "full_name": "X Y"}).status_code == 409
    assert client.post("/api/auth/register", json={"email": "b@example.com", "password": "short", "full_name": "B B"}).status_code == 422


def test_csrf_header_required_for_cookie_requests(user_client):
    r = user_client.post("/api/auth/logout", headers={"X-Requested-With": ""})
    assert r.status_code == 403


def test_bearer_token_auth(client):
    token = register(client)["access_token"]
    bare = _client()
    bare.cookies.clear()
    assert bare.get("/api/wallet", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_password_change_invalidates_old_tokens(client):
    token = register(client)["access_token"]
    r = client.post("/api/account/password", json={"current_password": "secret@123", "new_password": "newpass#456"})
    assert r.status_code == 200
    other = _client()
    assert other.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 200  # current session refreshed


# ---------------------------------------------------------------- numbers
def test_countries_and_service_catalogue(client):
    countries = client.get("/api/countries?with_stock=true").json()
    assert {c["iso_code"]: c["available_count"] for c in countries} == {"KE": 2, "GB": 1}  # inactive line hidden
    services = {s["slug"]: s for s in client.get("/api/number-services").json()}
    assert list(services)[0] == "general"  # general use is listed first
    assert services["whatsapp"]["from_price"]["price_usd"] == 500 and services["general"]["from_price"]["price_usd"] == 1000
    assert client.get("/api/numbers").status_code == 404  # individual lines are no longer listed publicly


# ---------------------------------------------------------------- payments (credits)
def test_payments_not_configured_returns_503(user_client, monkeypatch):
    from core.config import settings
    pid = pack_id(10)
    monkeypatch.setattr(settings, "PAYSTACK_SECRET_KEY", "")
    r = user_client.post("/api/payments/paystack/initialize", json={"pack_id": pid})
    assert r.status_code == 503
    assert user_client.get("/api/payments/config").json()["configured"] is False


def test_packs_are_priced_in_kes_at_the_current_rate(client, admin_client):
    pack_id(10)
    packs = client.get("/api/wallet/packs").json()
    p10 = next(p for p in packs if p["credits"] == 1000)
    assert (p10["price_kes"], p10["fee_amount"], p10["total"]) == (129900, 0, 129900)
    # a top-up fee set by the admin is added to the KES charge
    admin_client.post("/api/admin/pricing", json={"usd_kes_rate": "130.00", "fee_percent": "2", "fee_fixed": 0})
    p10 = next(p for p in client.get("/api/wallet/packs").json() if p["credits"] == 1000)
    assert (p10["price_kes"], p10["fee_amount"], p10["total"]) == (130000, 2600, 132600)
    # hidden packs cannot be bought
    admin_client.patch(f"/api/admin/credit-packs/{p10['id']}", json={"is_active": False})
    assert all(p["id"] != p10["id"] for p in client.get("/api/wallet/packs").json())


def test_topup_verify_is_idempotent_and_adds_credits(user_client, paystack):
    ref = credit_wallet(user_client, paystack, 10)
    assert paystack.transactions[ref]["amount"] == 129900 and paystack.transactions[ref]["currency"] == "KES"
    w = user_client.get("/api/wallet").json()
    assert (w["balance"], w["currency"], w["balance_kes"]) == (1000, "USD", 129900)
    user_client.get(f"/api/payments/paystack/verify/{ref}")   # verifying again must not double-credit
    assert user_client.get("/api/wallet").json()["balance"] == 1000
    ledger = user_client.get("/api/wallet/ledger").json()
    assert ledger["total"] == 1 and ledger["items"][0]["reference"] == f"DEP-{ref}" and ledger["items"][0]["currency"] == "USD"
    tx = user_client.get("/api/wallet/transactions").json()["items"][0]
    assert (tx["amount"], tx["currency"], tx["amount_usd"], tx["fx_rate"]) == (129900, "KES", 1000, 129.9)


def test_unpaid_topup_not_credited(user_client, paystack):
    r = user_client.post("/api/payments/paystack/initialize", json={"pack_id": pack_id(5)})
    ref = r.json()["reference"]
    assert r.json()["authorization_url"].startswith("https://checkout.paystack.com/")
    tx = user_client.get(f"/api/payments/paystack/verify/{ref}").json()
    assert tx["status"] == "pending"  # "abandoned" at Paystack = not completed yet
    assert user_client.get("/api/wallet").json()["balance"] == 0


def test_amount_mismatch_not_credited(user_client, paystack):
    ref = user_client.post("/api/payments/paystack/initialize", json={"pack_id": pack_id(5)}).json()["reference"]
    paystack.mark_paid(ref, amount=100)
    tx = user_client.get(f"/api/payments/paystack/verify/{ref}").json()
    assert tx["status"] == "failed"
    assert user_client.get("/api/wallet").json()["balance"] == 0


def test_webhook_signature_and_idempotency(user_client, paystack):
    ref = user_client.post("/api/payments/paystack/initialize", json={"pack_id": pack_id(5)}).json()["reference"]
    paystack.mark_paid(ref)
    body = json.dumps({"event": "charge.success", "data": {"reference": ref, "amount": 64950}}).encode()
    anon = _client()
    assert anon.post("/api/payments/paystack/webhook", content=body, headers={"x-paystack-signature": "bad"}).status_code == 401
    sig = hmac.new(b"sk_test_voxline", body, hashlib.sha512).hexdigest()
    for _ in range(3):
        assert anon.post("/api/payments/paystack/webhook", content=body, headers={"x-paystack-signature": sig}).status_code == 200
    assert user_client.get("/api/wallet").json()["balance"] == 500


def test_cannot_verify_other_users_transaction(user_client, paystack):
    ref = user_client.post("/api/payments/paystack/initialize", json={"pack_id": pack_id(5)}).json()["reference"]
    other = _client()
    register(other, email="bob@example.com", name="Bob")
    assert other.get(f"/api/payments/paystack/verify/{ref}").status_code == 404


def test_orders_cannot_be_paid_with_paystack_directly(user_client):
    ref = order_number(user_client).json()["reference"]
    assert user_client.post(f"/api/orders/{ref}/paystack").status_code in (404, 405)


# ---------------------------------------------------------------- orders & progress
def test_order_with_insufficient_credits_stays_pending(user_client, admin_client):
    r = order_number(user_client)
    assert r.status_code == 201, r.text
    o = r.json()
    assert o["status"] == "pending" and o["payment_status"] == "unpaid"
    assert (o["amount"], o["currency"], o["fee_amount"]) == (500, "USD", 0)
    assert o["item_label"] == "WhatsApp number" and o["number_mode"] == "activation" and o["delivery_method"] == "sms"
    assert o["assigned_number"] is None  # the line is revealed only after payment
    assert admin_number(admin_client, "+254711000001")["status"] == "reserved"
    # another customer gets the other Kenyan line, a third finds none free
    other = _client()
    register(other, email="bob@example.com", name="Bob")
    assert order_number(other).status_code == 201
    assert admin_number(admin_client, "+254711000002")["status"] == "reserved"
    third = _client()
    register(third, email="cy@example.com", name="Cy")
    assert order_number(third).status_code == 409
    # cancel releases the line
    assert user_client.post(f"/api/orders/{o['reference']}/cancel").json()["status"] == "cancelled"
    assert admin_number(admin_client, "+254711000001")["status"] == "available"


def test_number_is_active_and_visible_right_after_payment(user_client, admin_client, paystack):
    credit_wallet(user_client, paystack, 50)
    o = order_number(user_client, mode="rental", rental_days=30).json()
    # paid with credits → assigned and active in the same request, no admin step
    assert o["status"] == "active" and o["payment_status"] == "paid" and o["payment_method"] == "credits"
    assert o["assigned_number"] == "+254711000001" and o["billing_period_days"] == 30
    assert (o["amount"], o["currency"], o["price_usd"]) == (2400, "USD", 2400)
    assert o["price_kes"] == pricing.to_kes(2400, "USD", Decimal("129.90"))   # KES reference only
    assert user_client.get("/api/wallet").json()["balance"] == 5000 - 2400

    mine = user_client.get("/api/my-numbers").json()
    assert len(mine) == 1 and mine[0]["number"] == "+254711000001"
    assert mine[0]["number_service"] == "WhatsApp" and mine[0]["number_mode"] == "rental"
    assert mine[0]["expires_at"] is not None and mine[0]["telecom_connected"] is False
    assert mine[0]["can_receive_sms"] is False  # not connected to any provider
    nid = mine[0]["id"]
    feats = user_client.get(f"/api/my-numbers/{nid}/features").json()
    assert feats["sms"]["available"] is False and "provider" in feats["sms"]["reason"]
    assert user_client.get(f"/api/my-numbers/{nid}/messages").status_code == 503

    prog = user_client.get(f"/api/progress/{o['reference']}").json()
    assert [e["status"] for e in prog["events"]] == ["pending", "payment_confirmed", "processing", "active"]
    # rentals can't be cancelled for a refund by the customer
    assert user_client.post(f"/api/orders/{o['reference']}/cancel").status_code == 409
    oid = admin_order_id(admin_client, o["reference"])
    assert admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "completed"}).status_code == 200


def test_admin_failing_unused_activation_refunds(user_client, admin_client, paystack):
    credit_wallet(user_client, paystack, 10)
    o = order_number(user_client).json()
    assert o["status"] == "active" and o["payment_status"] == "paid"
    r = admin_client.patch(f"/api/admin/orders/{admin_order_id(admin_client, o['reference'])}/status",
                           json={"status": "failed", "note": "Carrier rejected"})
    assert r.json()["payment_status"] == "refunded"
    assert user_client.get("/api/wallet").json()["balance"] == 1000
    assert admin_number(admin_client, o["assigned_number"])["status"] == "available"


def test_users_cannot_see_each_others_orders(user_client):
    ref = order_number(user_client, country="GB").json()["reference"]
    other = _client()
    register(other, email="bob@example.com", name="Bob")
    assert other.get(f"/api/progress/{ref}").status_code == 404
    assert other.post(f"/api/orders/{ref}/pay").status_code == 404
    assert other.get("/api/progress").json()["total"] == 0


# ---------------------------------------------------------------- admin
def test_admin_requires_role(user_client):
    assert user_client.get("/api/admin/users").status_code == 403
    assert _client().get("/api/admin/users").status_code == 401


def test_admin_number_crud(admin_client):
    countries = admin_client.get("/api/admin/countries").json()
    ke = next(c for c in countries if c["iso_code"] == "KE")
    r = admin_client.post("/api/admin/numbers", json={"number": "+254 799 123 456", "country_id": ke["id"], "voice_capable": True})
    assert r.status_code == 201, r.text
    n = r.json()
    assert n["number"] == "+254799123456" and n["provider"] == "manual" and n["price"] is None
    assert admin_client.post("/api/admin/numbers", json={"number": "+447700111222", "country_id": ke["id"]}).status_code == 422
    assert admin_client.patch(f"/api/admin/numbers/{n['id']}", json={"status": "inactive"}).json()["status"] == "inactive"
    assert admin_client.patch(f"/api/admin/numbers/{n['id']}", json={"status": "assigned"}).status_code == 422
    assert admin_client.delete(f"/api/admin/numbers/{n['id']}").status_code == 200


def test_admin_suspend_user_ends_session(admin_client, user_client):
    uid = next(u["id"] for u in admin_client.get("/api/admin/users").json()["items"] if u["email"] == "ann@example.com")
    assert admin_client.patch(f"/api/admin/users/{uid}", json={"is_active": False}).status_code == 200
    assert user_client.get("/api/auth/me").status_code == 401


def test_credit_packs_start_at_5_in_5_dollar_steps(admin_client, client):
    for bad in (100, 400, 700, 1250):
        r = admin_client.post("/api/admin/credit-packs", json={"credits": bad})
        assert r.status_code == 422, (bad, r.text)
    ok = admin_client.post("/api/admin/credit-packs", json={"credits": 3500, "label": "Test"})
    assert ok.status_code == 201, ok.text
    assert admin_client.patch(f"/api/admin/credit-packs/{ok.json()['id']}", json={"credits": 3550}).status_code == 422
    # a stray pack under $5 in the database is never offered
    from database import SessionLocal
    from models.credit_pack import CreditPack
    db = SessionLocal()
    db.add(CreditPack(credits=200, is_active=True))
    db.commit()
    db.close()
    offered = [p["credits"] for p in client.get("/api/wallet/packs").json()]
    assert 200 not in offered and 3500 in offered
    assert all(c >= 500 and c % 500 == 0 for c in offered)
