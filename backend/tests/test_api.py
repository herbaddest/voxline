import hashlib
import hmac
import json

from tests.conftest import _client, credit_wallet, register


def number_id(c, number):
    items = c.get("/api/numbers?page_size=100").json()["items"]
    return next(i["id"] for i in items if i["number"] == number)


# ---------------------------------------------------------------- auth
def test_register_login_logout(client):
    register(client)
    assert client.get("/api/auth/me").json()["email"] == "ann@example.com"
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
    r = client.post("/api/auth/login", json={"email": "ANN@example.com", "password": "secret123"})
    assert r.status_code == 200
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/login", json={"email": "ann@example.com", "password": "wrong999"}).status_code == 401


def test_duplicate_and_weak_password(client):
    register(client)
    assert client.post("/api/auth/register", json={"email": "ann@example.com", "password": "secret123", "full_name": "X Y"}).status_code == 409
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
    r = client.post("/api/account/password", json={"current_password": "secret123", "new_password": "newpass456"})
    assert r.status_code == 200
    other = _client()
    assert other.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 200  # current session refreshed


# ---------------------------------------------------------------- numbers
def test_catalogue_filters(client):
    data = client.get("/api/numbers").json()
    assert data["total"] == 3  # inactive number hidden
    assert client.get("/api/numbers?country=GB").json()["total"] == 1
    assert client.get("/api/numbers?q=kenya").json()["total"] == 2
    countries = client.get("/api/countries?with_stock=true").json()
    assert {c["iso_code"]: c["available_count"] for c in countries} == {"KE": 2, "GB": 1}
    first = data["items"][0]
    assert first["connection_status"] == "not_connected"
    assert "owner_id" not in first and "notes" not in first


# ---------------------------------------------------------------- payments
def test_payments_not_configured_returns_503(user_client, monkeypatch):
    from core.config import settings
    monkeypatch.setattr(settings, "PAYSTACK_SECRET_KEY", "")
    r = user_client.post("/api/payments/paystack/initialize", json={"amount": 500})
    assert r.status_code == 503
    assert user_client.get("/api/payments/config").json()["configured"] is False


def test_deposit_verify_is_idempotent(user_client, paystack):
    ref = credit_wallet(user_client, paystack, 1000)
    assert user_client.get("/api/wallet").json()["balance"] == 100000
    # verifying again must not double-credit
    user_client.get(f"/api/payments/paystack/verify/{ref}")
    assert user_client.get("/api/wallet").json()["balance"] == 100000
    ledger = user_client.get("/api/wallet/ledger").json()
    assert ledger["total"] == 1 and ledger["items"][0]["reference"] == f"DEP-{ref}"


def test_unpaid_deposit_not_credited(user_client, paystack):
    r = user_client.post("/api/payments/paystack/initialize", json={"amount": 500})
    ref = r.json()["reference"]
    assert r.json()["authorization_url"].startswith("https://checkout.paystack.com/")
    tx = user_client.get(f"/api/payments/paystack/verify/{ref}").json()
    assert tx["status"] == "pending"  # "abandoned" at Paystack = not completed yet
    assert user_client.get("/api/wallet").json()["balance"] == 0


def test_amount_mismatch_not_credited(user_client, paystack):
    ref = user_client.post("/api/payments/paystack/initialize", json={"amount": 500}).json()["reference"]
    paystack.mark_paid(ref, amount=100)
    tx = user_client.get(f"/api/payments/paystack/verify/{ref}").json()
    assert tx["status"] == "failed"
    assert user_client.get("/api/wallet").json()["balance"] == 0


def test_webhook_signature_and_idempotency(user_client, paystack):
    ref = user_client.post("/api/payments/paystack/initialize", json={"amount": 500}).json()["reference"]
    paystack.mark_paid(ref)
    body = json.dumps({"event": "charge.success", "data": {"reference": ref, "amount": 50000}}).encode()
    anon = _client()
    assert anon.post("/api/payments/paystack/webhook", content=body, headers={"x-paystack-signature": "bad"}).status_code == 401
    sig = hmac.new(b"sk_test_voxline", body, hashlib.sha512).hexdigest()
    for _ in range(3):
        assert anon.post("/api/payments/paystack/webhook", content=body, headers={"x-paystack-signature": sig}).status_code == 200
    assert user_client.get("/api/wallet").json()["balance"] == 50000


def test_cannot_verify_other_users_transaction(user_client, paystack):
    ref = user_client.post("/api/payments/paystack/initialize", json={"amount": 500}).json()["reference"]
    other = _client()
    register(other, email="bob@example.com", name="Bob")
    assert other.get(f"/api/payments/paystack/verify/{ref}").status_code == 404


# ---------------------------------------------------------------- orders & progress
def test_order_with_insufficient_funds_stays_pending(user_client):
    nid = number_id(user_client, "+254711000001")
    r = user_client.post("/api/orders", json={"service_type": "number", "item_id": nid})
    assert r.status_code == 201
    o = r.json()
    assert o["status"] == "pending" and o["payment_status"] == "unpaid"
    assert user_client.get(f"/api/numbers/{nid}").json()["status"] == "reserved"
    # someone else cannot take it
    other = _client()
    register(other, email="bob@example.com", name="Bob")
    assert other.post("/api/orders", json={"service_type": "number", "item_id": nid}).status_code == 409
    # cancel releases it
    assert user_client.post(f"/api/orders/{o['reference']}/cancel").json()["status"] == "cancelled"
    assert user_client.get(f"/api/numbers/{nid}").json()["status"] == "available"


def test_full_order_lifecycle(user_client, admin_client, paystack):
    credit_wallet(user_client, paystack, 1000)
    nid = number_id(user_client, "+254711000001")
    o = user_client.post("/api/orders", json={"service_type": "number", "item_id": nid}).json()
    assert o["status"] == "payment_confirmed" and o["payment_status"] == "paid"
    assert user_client.get("/api/wallet").json()["balance"] == 50000

    admin_orders = admin_client.get("/api/admin/orders").json()["items"]
    oid = admin_orders[0]["id"]
    # admin cannot jump to completed or fake payment confirmation
    assert admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "completed"}).status_code == 409
    assert admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "processing"}).status_code == 200
    r = admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "active", "note": "Line ready"})
    assert r.status_code == 200 and r.json()["status"] == "active"

    mine = user_client.get("/api/my-numbers").json()
    assert len(mine) == 1 and mine[0]["number"] == "+254711000001"
    assert mine[0]["expires_at"] is not None
    assert mine[0]["can_receive_sms"] is False  # not connected to any provider
    feats = user_client.get(f"/api/my-numbers/{nid}/features").json()
    assert feats["sms"]["available"] is False and "provider" in feats["sms"]["reason"]
    assert user_client.get(f"/api/my-numbers/{nid}/messages").status_code == 503

    prog = user_client.get(f"/api/progress/{o['reference']}").json()
    assert [e["status"] for e in prog["events"]] == ["pending", "payment_confirmed", "processing", "active"]
    assert user_client.get("/api/account/notifications/unread-count").json()["unread"] >= 3


def test_cancel_paid_order_refunds(user_client, admin_client, paystack):
    credit_wallet(user_client, paystack, 1000)
    nid = number_id(user_client, "+254711000002")
    user_client.post("/api/orders", json={"service_type": "number", "item_id": nid})
    oid = admin_client.get("/api/admin/orders").json()["items"][0]["id"]
    r = admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "failed", "note": "Carrier rejected"})
    assert r.json()["payment_status"] == "refunded"
    assert user_client.get("/api/wallet").json()["balance"] == 100000
    assert user_client.get(f"/api/numbers/{nid}").json()["status"] == "available"


def test_users_cannot_see_each_others_orders(user_client):
    nid = number_id(user_client, "+447700000001")
    ref = user_client.post("/api/orders", json={"service_type": "number", "item_id": nid}).json()["reference"]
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
    r = admin_client.post("/api/admin/numbers", json={"number": "+254 799 123 456", "country_id": ke["id"], "price": 45000})
    assert r.status_code == 201, r.text
    n = r.json()
    assert n["number"] == "+254799123456" and n["provider"] == "manual"
    assert admin_client.post("/api/admin/numbers", json={"number": "+447700111222", "country_id": ke["id"], "price": 1}).status_code == 422
    assert admin_client.patch(f"/api/admin/numbers/{n['id']}", json={"price": 55000, "status": "inactive"}).json()["price"] == 55000
    assert admin_client.patch(f"/api/admin/numbers/{n['id']}", json={"status": "assigned"}).status_code == 422
    assert admin_client.delete(f"/api/admin/numbers/{n['id']}").status_code == 200


def test_admin_suspend_user_ends_session(admin_client, user_client):
    uid = next(u["id"] for u in admin_client.get("/api/admin/users").json()["items"] if u["email"] == "ann@example.com")
    assert admin_client.patch(f"/api/admin/users/{uid}", json={"is_active": False}).status_code == 200
    assert user_client.get("/api/auth/me").status_code == 401
