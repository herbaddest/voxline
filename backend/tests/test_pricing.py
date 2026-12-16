"""Dual-currency pricing: central conversion, admin-managed rate, frozen order snapshots, M-Pesa (Palpluss) top-ups."""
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


def test_order_freezes_rate_and_admin_rate_change_applies_to_new_orders(user_client, admin_client, palpluss, usd_proxy):
    usd_id, kes_id = usd_proxy
    credit_wallet(user_client, palpluss, 20)
    q = user_client.get("/api/orders/quote", params={"service_type": "proxy", "item_id": usd_id}).json()
    assert (q["price_usd"], q["price_kes"], q["fee_amount"], q["total"], q["currency"]) == (385, 50012, 0, 385, "USD")

    o1 = user_client.post("/api/orders", json={"service_type": "proxy", "item_id": usd_id}).json()
    assert o1["status"] == "payment_confirmed" and o1["payment_method"] == "credits"
    assert (o1["amount"], o1["currency"], o1["list_price"], o1["list_currency"], o1["price_kes"], o1["fx_rate"]) == \
        (385, "USD", 385, "USD", 50012, 129.9)
    assert user_client.get("/api/wallet").json()["balance"] == 2000 - 385

    # Only admins may change the rate
    assert user_client.post("/api/admin/pricing", json={"usd_kes_rate": "140"}).status_code == 403
    r = admin_client.post("/api/admin/pricing", json={"usd_kes_rate": "140.00", "fee_percent": "2", "fee_fixed": 500, "note": "Dec rate"})
    assert r.status_code == 200 and r.json()["usd_kes_rate"] == 140.0 and r.json()["source"] == "admin"
    assert client_get_public_rate(user_client) == 140.0

    # A KES-priced item costs its USD equivalent in credits at the new rate; fees only apply to top-ups
    o2 = user_client.post("/api/orders", json={"service_type": "proxy", "item_id": kes_id}).json()
    assert (o2["amount"], o2["currency"], o2["price_kes"], o2["fee_amount"], o2["fx_rate"]) == (286, "USD", 40000, 0, 140.0)
    # The first order keeps its historical pricing
    again = user_client.get(f"/api/progress/{o1['reference']}").json()
    assert (again["amount"], again["fx_rate"]) == (385, 129.9)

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


def test_topup_stores_rate_and_fee(user_client, admin_client, palpluss):
    admin_client.post("/api/admin/pricing", json={"usd_kes_rate": "130.00", "fee_percent": "1", "fee_fixed": 1000})
    ref = credit_wallet(user_client, palpluss, 10)
    tx = user_client.get("/api/wallet/transactions").json()["items"][0]
    # $10 → KES 1,300.00 + 1% (13.00) + KES 10.00 fixed
    assert (tx["amount"], tx["fee_amount"], tx["amount_usd"], tx["fx_rate"]) == (130000 + 1300 + 1000, 2300, 1000, 130.0)
    assert palpluss.by_ref(ref)["amount"] == 1323          # whole shillings sent to M-Pesa
    assert user_client.get("/api/wallet").json()["balance"] == 1000      # the fee never reduces credits


def test_legacy_kes_order_refunds_in_credits_at_its_own_rate(user_client, admin_client, palpluss, usd_proxy):
    """Orders placed before credits were charged in KES; refunding them converts at the order's stored rate."""
    usd_id, _ = usd_proxy
    credit_wallet(user_client, palpluss, 10)
    o = user_client.post("/api/orders", json={"service_type": "proxy", "item_id": usd_id}).json()
    db = SessionLocal()
    order = db.query(Order).filter_by(reference=o["reference"]).one()
    order.amount, order.currency, order.fx_rate = 50012, "KES", Decimal("129.90")
    db.commit()
    db.close()
    oid = next(x["id"] for x in admin_client.get("/api/admin/orders").json()["items"] if x["reference"] == o["reference"])
    assert admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "cancelled"}).json()["payment_status"] == "refunded"
    assert user_client.get("/api/wallet").json()["balance"] == 1000      # 615 left + 385 refunded
