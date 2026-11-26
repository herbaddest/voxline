"""Dual-currency pricing: central conversion, admin-managed rate, frozen order snapshots, Paystack order payments."""
from decimal import Decimal

import pytest

from tests.conftest import _client, credit_wallet, register
from database import SessionLocal
from models.number import Country
from models.order import Order
from models.proxy import ProxyIPType, ProxyProduct, ProxyProtocol
from services import pricing


@pytest.fixture()
def usd_proxy():
    db = SessionLocal()
    ke = db.query(Country).filter_by(iso_code="KE").one()
    cheap = ProxyProduct(name="USD proxy", country_id=ke.id, protocol=ProxyProtocol.http, ip_type=ProxyIPType.datacenter,
                         duration_days=30, price=385, currency="USD", stock=5)          # $3.85
    pricey = ProxyProduct(name="KES proxy", country_id=ke.id, protocol=ProxyProtocol.http, ip_type=ProxyIPType.datacenter,
                          duration_days=30, price=40000, currency="KES", stock=5)        # KES 400 ≈ $3.08
    db.add_all([cheap, pricey])
    db.commit()
    ids = cheap.id, pricey.id
    db.close()
    return ids


def test_conversion_helpers():
    rate = pricing.Rate(Decimal("129.90"), Decimal("0"), 0, None, None)
    assert pricing.dual(50000, "KES", rate) == (385, 50000)         # KES 500.00 → $3.85
    assert pricing.dual(385, "USD", rate) == (385, 50012)           # $3.85 → KES 500.12 (half-up to the cent)
    fee_rate = pricing.Rate(Decimal("130"), Decimal("2.5"), 1000, None, None)
    q = pricing.quote(1000, "USD", fee_rate)                        # $10 → KES 1,300 + 2.5% + KES 10
    assert (q.price_kes, q.fee_amount, q.total) == (130000, 3250 + 1000, 134250)


def test_catalogue_shows_both_currencies_and_sorts_by_value(client, usd_proxy):
    wa = client.get("/api/number-services/whatsapp").json()
    ke = next(c for c in wa["countries"] if c["country"]["iso_code"] == "KE")
    assert ke["activation"]["currency"] == "USD" and ke["activation"]["price_usd"] == 500
    assert ke["activation"]["price_kes"] == pricing.to_kes(500, "USD", Decimal("129.90"))

    items = client.get("/api/proxies", params={"sort": "price_asc"}).json()["items"]
    assert [i["name"] for i in items] == ["KES proxy", "USD proxy"]  # KES 400 < $3.85 (KES 500.12)
    usd = items[1]
    assert (usd["price"], usd["currency"], usd["price_usd"], usd["price_kes"]) == (385, "USD", 385, 50012)


def test_order_freezes_rate_and_admin_rate_change_applies_to_new_orders(user_client, admin_client, paystack, usd_proxy):
    usd_id, _ = usd_proxy
    credit_wallet(user_client, paystack, 2000)
    q = user_client.get("/api/orders/quote", params={"service_type": "proxy", "item_id": usd_id}).json()
    assert (q["price_usd"], q["price_kes"], q["fee_amount"], q["total"], q["currency"]) == (385, 50012, 0, 50012, "KES")

    o1 = user_client.post("/api/orders", json={"service_type": "proxy", "item_id": usd_id}).json()
    assert o1["status"] == "payment_confirmed"
    assert (o1["amount"], o1["currency"], o1["list_price"], o1["list_currency"], o1["price_usd"], o1["fx_rate"]) == \
        (50012, "KES", 385, "USD", 385, 129.9)
    assert user_client.get("/api/wallet").json()["balance"] == 200000 - 50012

    # Only admins may change the rate
    assert user_client.post("/api/admin/pricing", json={"usd_kes_rate": "140"}).status_code == 403
    r = admin_client.post("/api/admin/pricing", json={"usd_kes_rate": "140.00", "fee_percent": "2", "fee_fixed": 500, "note": "Dec rate"})
    assert r.status_code == 200 and r.json()["usd_kes_rate"] == 140.0 and r.json()["source"] == "admin"
    assert client_get_public_rate(user_client) == 140.0

    o2 = user_client.post("/api/orders", json={"service_type": "proxy", "item_id": usd_id}).json()
    # $3.85 × 140 = KES 539.00; fee 2% = 10.78 + 5.00 fixed
    assert (o2["price_kes"], o2["fee_amount"], o2["amount"], o2["fx_rate"]) == (53900, 1078 + 500, 53900 + 1578, 140.0)
    # The first order keeps its historical pricing
    again = user_client.get(f"/api/progress/{o1['reference']}").json()
    assert (again["amount"], again["fx_rate"]) == (50012, 129.9)

    hist = admin_client.get("/api/admin/pricing/history").json()
    assert hist["total"] == 1 and hist["items"][0]["created_by_email"] == "admin@example.com"


def client_get_public_rate(c):
    return c.get("/api/pricing").json()["usd_kes_rate"]


def test_admin_can_price_products_in_usd(admin_client):
    db = SessionLocal()
    ke_id = db.query(Country).filter_by(iso_code="KE").one().id
    db.close()
    r = admin_client.post("/api/admin/proxy-products", json={
        "name": "Admin USD proxy", "country_id": ke_id, "protocol": "socks5", "ip_type": "residential",
        "duration_days": 30, "price": 1250, "currency": "USD"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert (body["currency"], body["price_usd"], body["price_kes"]) == ("USD", 1250, 162375)
    bad = admin_client.post("/api/admin/proxy-products", json={
        "name": "Euro proxy", "country_id": ke_id, "protocol": "socks5", "ip_type": "residential",
        "duration_days": 30, "price": 1250, "currency": "EUR"})
    assert bad.status_code == 422


def test_paystack_order_payment_marks_paid_only_after_verification(user_client, paystack, usd_proxy):
    usd_id, _ = usd_proxy
    o = user_client.post("/api/orders", json={"service_type": "proxy", "item_id": usd_id}).json()
    assert o["status"] == "pending"  # empty wallet

    r = user_client.post(f"/api/orders/{o['reference']}/paystack")
    assert r.status_code == 201, r.text
    ref = r.json()["reference"]
    assert paystack.transactions[ref]["amount"] == o["amount"] and paystack.transactions[ref]["currency"] == "KES"

    # Not paid on Paystack yet: verifying must not mark the order paid
    assert user_client.get(f"/api/payments/paystack/verify/{ref}").json()["status"] == "pending"
    assert user_client.get(f"/api/progress/{o['reference']}").json()["payment_status"] == "unpaid"

    paystack.mark_paid(ref)
    tx = user_client.get(f"/api/payments/paystack/verify/{ref}").json()
    assert tx["status"] == "success" and tx["order_reference"] == o["reference"] and tx["purpose"] == "order_payment"
    assert tx["fx_rate"] == 129.9 and tx["amount_usd"] == 385
    paid = user_client.get(f"/api/progress/{o['reference']}").json()
    assert (paid["status"], paid["payment_status"], paid["payment_method"]) == ("payment_confirmed", "paid", "paystack")
    assert user_client.get("/api/wallet").json()["balance"] == 0      # credited then debited
    # Repeat verification is a no-op
    user_client.get(f"/api/payments/paystack/verify/{ref}")
    assert user_client.get("/api/wallet").json()["balance"] == 0


def test_paystack_order_payment_amount_mismatch_is_not_paid(user_client, paystack, usd_proxy):
    usd_id, _ = usd_proxy
    o = user_client.post("/api/orders", json={"service_type": "proxy", "item_id": usd_id}).json()
    ref = user_client.post(f"/api/orders/{o['reference']}/paystack").json()["reference"]
    paystack.mark_paid(ref, amount=100)
    assert user_client.get(f"/api/payments/paystack/verify/{ref}").json()["status"] == "failed"
    assert user_client.get(f"/api/progress/{o['reference']}").json()["payment_status"] == "unpaid"
    assert user_client.get("/api/wallet").json()["balance"] == 0


def test_paystack_payment_after_reservation_expired_keeps_funds_in_wallet(user_client, paystack, usd_proxy):
    usd_id, _ = usd_proxy
    o = user_client.post("/api/orders", json={"service_type": "proxy", "item_id": usd_id}).json()
    ref = user_client.post(f"/api/orders/{o['reference']}/paystack").json()["reference"]
    db = SessionLocal()
    from datetime import timedelta
    from core.time import utcnow
    order = db.query(Order).filter_by(reference=o["reference"]).one()
    order.reserved_until = utcnow() - timedelta(minutes=1)
    db.commit()
    db.close()
    paystack.mark_paid(ref)
    assert user_client.get(f"/api/payments/paystack/verify/{ref}").json()["status"] == "success"
    after = user_client.get(f"/api/progress/{o['reference']}").json()
    assert after["status"] == "cancelled" and after["payment_status"] == "unpaid"
    assert user_client.get("/api/wallet").json()["balance"] == o["amount"]   # nothing lost


def test_cannot_start_paystack_for_someone_elses_order(user_client, paystack, usd_proxy):
    usd_id, _ = usd_proxy
    o = user_client.post("/api/orders", json={"service_type": "proxy", "item_id": usd_id}).json()
    other = _client()
    register(other, email="eve@example.com")
    assert other.post(f"/api/orders/{o['reference']}/paystack").status_code == 404
