"""v6: numbers sold per service (activation / rental), SMS vs voice delivery, price floors, IPv6 proxies."""
from datetime import timedelta
from decimal import Decimal

from database import SessionLocal
from core.time import utcnow
from models.number import Country, PhoneNumber
from models.order import Order
from models.telecom import InboundMessage
from services import pricing
from tests.conftest import _client, admin_number, admin_order_id, credit_wallet, order_number, register


def _offer(detail: dict, iso: str) -> dict | None:
    return next((c for c in detail["countries"] if c["country"]["iso_code"] == iso), None)


def _activate(user, reference: str) -> dict:
    """Numbers go active as soon as they're paid; this just returns the live order."""
    o = user.get(f"/api/progress/{reference}").json()
    assert o["status"] == "active", o
    return o


def _end_window(reference: str) -> None:
    db = SessionLocal()
    o = db.query(Order).filter_by(reference=reference).one()
    # pretend the 20-minute window started 21 minutes ago
    o.activated_at = utcnow() - timedelta(minutes=21)
    o.activation_expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    db.close()


def _sms(number: str, sender: str, body: str, reference: str) -> None:
    db = SessionLocal()
    o = db.query(Order).filter_by(reference=reference).one()
    n = db.query(PhoneNumber).filter_by(number=number).one()
    db.add(InboundMessage(phone_number_id=n.id, user_id=o.user_id, sender=sender, body=body,
                          received_at=o.activated_at + timedelta(minutes=2), provider="test", provider_message_id=f"m-{reference}-{sender}"))
    db.commit()
    db.close()


# ---------------------------------------------------------------- catalogue & prices
def test_price_matrix_resolution(client):
    wa = client.get("/api/number-services/whatsapp").json()
    assert wa["activation_minutes"] == 20 and wa["rental_terms"] == [7, 30] and wa["telecom_connected"] is False
    ke, gb = _offer(wa, "KE"), _offer(wa, "GB")
    assert (ke["activation"]["price"], ke["rental_7d"]["price"], ke["rental_30d"]["price"]) == (500, 950, 2400)
    # GB overrides the activation price only; the rentals fall back to the default
    assert (gb["activation"]["price"], gb["rental_7d"]["price"], gb["rental_30d"]["price"]) == (650, 950, 2400)
    assert (ke["sms_stock"], ke["voice_stock"]) == (2, 1)
    # Telegram is switched off for Kenya
    tg = client.get("/api/number-services/telegram").json()
    assert _offer(tg, "KE") is None and _offer(tg, "GB") is not None
    assert client.get("/api/number-services/nope").status_code == 404


def test_quote_and_validation(user_client):
    q = user_client.get("/api/orders/quote", params={"service_type": "number", "number_service": "whatsapp", "country": "GB",
                                                     "mode": "activation"}).json()
    assert q["list_price"] == 650 and q["list_currency"] == "USD" and (q["total"], q["currency"]) == (650, "USD")
    assert q["price_kes"] == pricing.to_kes(650, "USD", Decimal("129.90"))   # reference only
    assert order_number(user_client, mode="rental", rental_days=14).status_code == 422       # unsupported term
    assert order_number(user_client, service="telegram", country="KE").status_code == 409     # not sold there
    assert user_client.post("/api/orders", json={"service_type": "number", "item_id": 1}).status_code == 422


def test_voice_delivery_needs_a_voice_line(user_client, admin_client):
    o = order_number(user_client, delivery="voice").json()
    assert o["delivery_method"] == "voice" and o["item_detail"].endswith("Voice call")
    assert admin_number(admin_client, "+254711000001")["status"] == "reserved"   # the only voice-capable KE line
    other = _client()
    register(other, email="bob@example.com", name="Bob")
    r = order_number(other, delivery="voice")
    assert r.status_code == 409 and "voice" in r.json()["detail"]
    assert order_number(other, delivery="sms").status_code == 201                  # SMS still has a line
    # voice costs the same as SMS
    assert o["price_usd"] == 500


# ---------------------------------------------------------------- activation window
def test_activation_without_code_is_refunded_and_line_not_reused(user_client, admin_client, paystack):
    credit_wallet(user_client, paystack, 30)
    o = order_number(user_client).json()
    line = o["assigned_number"]
    active = _activate(user_client, o["reference"])
    assert active["activation_expires_at"] is not None
    _end_window(o["reference"])
    # A Telegram message is not a WhatsApp code
    _sms(line, "Telegram", "Telegram code 55555", o["reference"])
    assert admin_client.post("/api/admin/maintenance/run").json()["closed_activations"] == 1

    prog = user_client.get(f"/api/progress/{o['reference']}").json()
    assert prog["status"] == "failed" and prog["payment_status"] == "refunded"
    assert user_client.get("/api/wallet").json()["balance"] == 3000
    assert admin_number(admin_client, line)["status"] == "available"
    # The line was used for WhatsApp once, so the next WhatsApp order gets the other Kenyan line…
    again = order_number(user_client).json()
    assert again["assigned_number"] != line
    # …while another service can still use it.
    gen = order_number(user_client, service="general").json()
    assert gen["assigned_number"] == line


def test_activation_with_code_completes_without_refund(user_client, admin_client, paystack):
    credit_wallet(user_client, paystack, 10)
    o = order_number(user_client).json()
    _activate(user_client, o["reference"])
    _end_window(o["reference"])
    _sms(o["assigned_number"], "WhatsApp", "Your WhatsApp code: 123-456", o["reference"])
    admin_client.post("/api/admin/maintenance/run")
    prog = user_client.get(f"/api/progress/{o['reference']}").json()
    assert prog["status"] == "completed" and prog["payment_status"] == "paid"
    assert user_client.get("/api/wallet").json()["balance"] == 1000 - o["amount"]
    assert admin_number(admin_client, o["assigned_number"])["status"] == "available"


def test_customer_can_cancel_activation_before_a_code_arrives(user_client, admin_client, paystack):
    credit_wallet(user_client, paystack, 10)
    o = order_number(user_client).json()
    assert o["status"] == "active" and o["assigned_number"] and o["activation_expires_at"]
    assert user_client.get("/api/wallet").json()["balance"] == 500
    prog = user_client.get(f"/api/progress/{o['reference']}").json()
    mine = user_client.get(f"/api/my-services/numbers/{prog['service_id']}").json()
    assert mine["can_cancel"] is True and mine["code_received"] is False
    r = user_client.post(f"/api/orders/{o['reference']}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "cancelled" and r.json()["payment_status"] == "refunded"
    assert user_client.get("/api/wallet").json()["balance"] == 1000
    assert admin_number(admin_client, o["assigned_number"])["status"] == "available"
    # the line is not handed out again for WhatsApp
    assert order_number(user_client).json()["assigned_number"] != o["assigned_number"]


def test_activation_cannot_be_cancelled_once_a_code_arrived(user_client, paystack):
    credit_wallet(user_client, paystack, 10)
    o = order_number(user_client).json()
    _sms(o["assigned_number"], "WhatsApp", "Your WhatsApp code: 222-333", o["reference"])
    mine = user_client.get(f"/api/my-services/numbers/{o['service_id']}").json()
    assert mine["code_received"] is True and mine["can_cancel"] is False
    r = user_client.post(f"/api/orders/{o['reference']}/cancel")
    assert r.status_code == 409 and "code" in r.json()["detail"]
    assert user_client.get("/api/wallet").json()["balance"] == 500


# ---------------------------------------------------------------- admin
def test_admin_services_and_price_floors(admin_client):
    r = admin_client.post("/api/admin/number-services", json={
        "slug": "Signal", "name": "Signal", "match_keywords": "signal",
        "default_prices": {"activation_price": 400}})
    assert r.status_code == 422 and "$5.00" in r.json()["detail"]
    r = admin_client.post("/api/admin/number-services", json={
        "slug": "signal", "name": "Signal", "default_prices": {"activation_price": 500, "rental_30d_price": 2000}})
    assert r.status_code == 201, r.text
    svc = r.json()
    assert svc["min_price_usd"] == "5.00" and svc["default"]["activation_price"] == 500
    # making it general use raises the floor to $10
    assert admin_client.patch(f"/api/admin/number-services/{svc['id']}", json={"is_general": True}).status_code == 422

    db = SessionLocal()
    ke_id = db.query(Country).filter_by(iso_code="KE").one().id
    db.close()
    r = admin_client.put(f"/api/admin/number-services/{svc['id']}/prices/{ke_id}", json={"activation_price": 700})
    assert r.status_code == 200 and r.json()["overrides"][0]["activation_price"] == 700
    assert admin_client.put(f"/api/admin/number-services/{svc['id']}/prices/{ke_id}", json={"activation_price": 100}).status_code == 422
    detail = admin_client.get("/api/number-services/signal").json()
    assert _offer(detail, "KE")["activation"]["price"] == 700 and _offer(detail, "GB")["activation"]["price"] == 500
    assert admin_client.delete(f"/api/admin/number-services/{svc['id']}/prices/{ke_id}").json()["overrides"] == []
    assert admin_client.delete(f"/api/admin/number-services/{svc['id']}").status_code == 200

    general = next(s for s in admin_client.get("/api/admin/number-services").json() if s["slug"] == "general")
    assert general["min_price_usd"] == "10.00"
    r = admin_client.put(f"/api/admin/number-services/{general['id']}/prices/default", json={"activation_price": 900})
    assert r.status_code == 422


def test_service_with_orders_cannot_be_deleted(user_client, admin_client):
    order_number(user_client)
    wa = next(s for s in admin_client.get("/api/admin/number-services").json() if s["slug"] == "whatsapp")
    assert wa["orders_count"] == 1
    assert admin_client.delete(f"/api/admin/number-services/{wa['id']}").status_code == 409
    assert user_client.get("/api/admin/number-services").status_code == 403


def test_proxy_floor_applies_to_ipv4_and_ipv6(admin_client, client):
    countries = admin_client.get("/api/admin/countries").json()
    ke = next(c for c in countries if c["iso_code"] == "KE")
    base = {"name": "Test proxy", "country_id": ke["id"], "protocol": "http", "ip_type": "datacenter", "duration_days": 30,
            "currency": "USD"}
    r = admin_client.post("/api/admin/proxy-products", json={**base, "price": 300})
    assert r.status_code == 422 and "$8.00" in r.json()["detail"]
    r6 = admin_client.post("/api/admin/proxy-products", json={**base, "name": "Cheap IPv6", "price": 120, "ip_version": "ipv6"})
    assert r6.status_code == 422 and "$8.00" in r6.json()["detail"]
    v4 = admin_client.post("/api/admin/proxy-products", json={**base, "price": 800})
    assert v4.status_code == 201 and v4.json()["ip_version"] == "ipv4"
    v6 = admin_client.post("/api/admin/proxy-products", json={**base, "name": "Test IPv6", "price": 800, "ip_version": "ipv6"})
    assert v6.status_code == 201, v6.text
    # lowering an existing product under the floor is refused
    assert admin_client.patch(f"/api/admin/proxy-products/{v6.json()['id']}", json={"price": 500}).status_code == 422
    items = client.get("/api/proxies", params={"ip_version": "ipv6"}).json()["items"]
    assert [i["name"] for i in items] == ["Test IPv6"]