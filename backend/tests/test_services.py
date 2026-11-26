"""Proxy and RDP marketplace: catalogue, lifecycle, stock, delivery and credential privacy."""
import pytest

from tests.conftest import _client, credit_wallet, register
from core.config import settings
from database import SessionLocal
from models.base import ProductStatus
from models.number import Country
from models.order import Order
from models.proxy import ProxyAuthMethod, ProxyIPType, ProxyOrder, ProxyProduct, ProxyProtocol
from models.rdp import OSFamily, RDPOrder, RDPPlan


@pytest.fixture()
def catalog():
    db = SessionLocal()
    ke = db.query(Country).filter_by(iso_code="KE").one()
    gb = db.query(Country).filter_by(iso_code="GB").one()
    items = {
        "proxy": ProxyProduct(name="Nairobi DC", country_id=ke.id, city="Nairobi", protocol=ProxyProtocol.socks5,
                              ip_type=ProxyIPType.datacenter, duration_days=30, price=45000, currency=settings.CURRENCY, stock=1),
        "proxy_ip": ProxyProduct(name="London IP-auth", country_id=gb.id, protocol=ProxyProtocol.http, ip_type=ProxyIPType.isp,
                                 auth_method=ProxyAuthMethod.ip_whitelist, duration_days=30, price=60000, currency=settings.CURRENCY),
        "proxy_off": ProxyProduct(name="Hidden", country_id=gb.id, protocol=ProxyProtocol.http, ip_type=ProxyIPType.isp,
                                  duration_days=30, price=60000, currency=settings.CURRENCY, status=ProductStatus.inactive, notes="secret note"),
        "rdp": RDPPlan(name="Starter Windows", country_id=ke.id, location="Nairobi", os_family=OSFamily.windows,
                       os_name="Windows Server 2022", cpu_cores=2, ram_gb=4, storage_gb=60, duration_days=30, price=250000,
                       currency=settings.CURRENCY, stock=2),
    }
    db.add_all(items.values())
    db.commit()
    ids = {k: v.id for k, v in items.items()}
    db.close()
    return ids


def _order_id(admin_client, ref):
    return admin_client.get("/api/admin/orders", params={"q": ref}).json()["items"][0]["id"]


def test_public_catalogue_filters_and_hides_admin_fields(client, catalog):
    r = client.get("/api/proxies").json()
    assert r["total"] == 2  # inactive product hidden
    assert all("notes" not in p and "stock" not in p for p in r["items"])
    assert client.get("/api/proxies", params={"country": "KE"}).json()["total"] == 1
    assert client.get("/api/proxies", params={"protocol": "http"}).json()["items"][0]["name"] == "London IP-auth"
    assert client.get(f"/api/proxies/{catalog['proxy_off']}").status_code == 404
    assert {c["iso_code"]: c["available_count"] for c in client.get("/api/proxies/countries").json()} == {"KE": 1, "GB": 1}
    rd = client.get("/api/rdps", params={"os_family": "windows", "min_ram": 4}).json()
    assert rd["total"] == 1 and rd["items"][0]["cpu_cores"] == 2 and rd["items"][0]["stock_label"] == "2 left"
    assert client.get("/api/rdps", params={"min_ram": 8}).json()["total"] == 0


def test_proxy_full_lifecycle_and_credential_privacy(user_client, admin_client, paystack, catalog):
    credit_wallet(user_client, paystack, 1000)
    o = user_client.post("/api/orders", json={"service_type": "proxy", "item_id": catalog["proxy"]}).json()
    assert o["status"] == "payment_confirmed" and o["service_type"] == "proxy" and o["item_label"] == "Nairobi DC"
    assert "SOCKS5" in o["item_detail"] and o["country_iso"] == "KE"
    # stock 1 → now sold out for everyone
    assert user_client.get(f"/api/proxies/{catalog['proxy']}").json()["in_stock"] is False
    other = _client()
    register(other, email="bob@example.com", name="Bob")
    assert other.post("/api/orders", json={"service_type": "proxy", "item_id": catalog["proxy"]}).status_code == 409

    mine = user_client.get("/api/my-services/proxies").json()
    assert len(mine) == 1 and mine[0]["service_status"] == "provisioning" and mine[0]["credentials_available"] is False
    sid = mine[0]["id"]
    assert user_client.get(f"/api/my-services/proxies/{sid}/credentials").status_code == 409

    oid = _order_id(admin_client, o["reference"])
    admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "processing"})
    # cannot activate before delivery details exist (manual provider)
    r = admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "active"})
    assert r.status_code == 409 and "Delivery" in r.json()["detail"]
    # user/pass proxy requires both
    assert admin_client.put(f"/api/admin/proxy-orders/{oid}/delivery", json={"host": "203.0.113.7", "port": 1080}).status_code == 422
    r = admin_client.put(f"/api/admin/proxy-orders/{oid}/delivery",
                         json={"host": "203.0.113.7", "port": 1080, "username": "vx_ann", "password": "S3cr3t-pw", "note": "Use SOCKS5h"})
    assert r.status_code == 200 and r.json()["delivery_set"] is True
    assert "S3cr3t-pw" not in r.text  # write-only, even for admins
    assert admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "active"}).status_code == 200

    # stored encrypted
    db = SessionLocal()
    enc = db.query(ProxyOrder).one().credentials_enc
    db.close()
    assert "S3cr3t-pw" not in enc

    # list/detail never include secrets
    for path in ("/api/my-services/proxies", f"/api/my-services/proxies/{sid}", f"/api/progress/{o['reference']}", "/api/progress"):
        body = user_client.get(path).text
        assert "S3cr3t-pw" not in body and "vx_ann" not in body, path
    detail = user_client.get(f"/api/my-services/proxies/{sid}").json()
    assert detail["service_status"] == "active" and detail["expires_at"] and detail["delivery_note"] == "Use SOCKS5h"

    r = user_client.get(f"/api/my-services/proxies/{sid}/credentials")
    assert r.status_code == 200 and r.headers["cache-control"].startswith("no-store")
    assert r.json()["connection_string"] == "socks5://vx_ann:S3cr3t-pw@203.0.113.7:1080"
    # other users and anonymous visitors get nothing
    assert other.get(f"/api/my-services/proxies/{sid}/credentials").status_code == 404
    assert other.get(f"/api/my-services/proxies/{sid}").status_code == 404
    assert other.get("/api/my-services/proxies").json() == []
    assert _client().get(f"/api/my-services/proxies/{sid}/credentials").status_code == 401

    # suspend hides credentials; resume restores
    assert admin_client.patch(f"/api/admin/proxy-orders/{oid}/service-status", json={"service_status": "suspended"}).status_code == 200
    assert user_client.get(f"/api/my-services/proxies/{sid}/credentials").status_code == 409
    admin_client.patch(f"/api/admin/proxy-orders/{oid}/service-status", json={"service_status": "active"})
    assert user_client.get(f"/api/my-services/proxies/{sid}/credentials").status_code == 200

    # cancelling an active service terminates it, no refund, no restock
    r = admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "cancelled", "note": "Abuse report"})
    assert r.json()["payment_status"] == "paid" and r.json()["service_status"] == "terminated"
    assert user_client.get(f"/api/my-services/proxies/{sid}/credentials").status_code == 409
    assert user_client.get(f"/api/proxies/{catalog['proxy']}").json()["in_stock"] is False


def test_rdp_cancel_before_delivery_refunds_and_restocks(user_client, admin_client, paystack, catalog):
    credit_wallet(user_client, paystack, 3000)
    o = user_client.post("/api/orders", json={"service_type": "rdp", "item_id": catalog["rdp"]}).json()
    assert o["status"] == "payment_confirmed" and "4 GB RAM" in o["item_detail"]
    assert user_client.get(f"/api/rdps/{catalog['rdp']}").json()["stock_label"] == "1 left"
    oid = _order_id(admin_client, o["reference"])
    r = admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "failed", "note": "No capacity"})
    assert r.json()["payment_status"] == "refunded"
    assert user_client.get("/api/wallet").json()["balance"] == 300000
    assert user_client.get(f"/api/rdps/{catalog['rdp']}").json()["stock_label"] == "2 left"
    assert user_client.get("/api/my-services/rdps").json() == []  # cancelled before delivery → hidden


def test_rdp_delivery_and_reveal(user_client, admin_client, paystack, catalog):
    credit_wallet(user_client, paystack, 3000)
    ref = user_client.post("/api/orders", json={"service_type": "rdp", "item_id": catalog["rdp"]}).json()["reference"]
    oid = _order_id(admin_client, ref)
    assert admin_client.put(f"/api/admin/proxy-orders/{oid}/delivery", json={"host": "x.example", "port": 1}).status_code == 404
    admin_client.put(f"/api/admin/rdp-orders/{oid}/delivery",
                     json={"host": "rdp1.example.net", "username": "Administrator", "password": "Rdp!pass99"})
    admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "processing"})
    assert admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "active"}).status_code == 200
    sid = user_client.get("/api/my-services/rdps").json()[0]["id"]
    c = user_client.get(f"/api/my-services/rdps/{sid}/credentials").json()
    assert c == {"host": "rdp1.example.net", "port": 3389, "username": "Administrator", "password": "Rdp!pass99"}
    assert "Rdp!pass99" not in admin_client.get("/api/admin/orders").text
    progress = user_client.get("/api/progress", params={"service_type": "rdp"}).json()
    assert progress["total"] == 1 and progress["items"][0]["service_id"] == sid


def test_unpaid_service_order_expires_and_restocks(user_client, catalog):
    o = user_client.post("/api/orders", json={"service_type": "proxy", "item_id": catalog["proxy"]}).json()
    assert o["status"] == "pending"
    assert user_client.get("/api/my-services/proxies").json() == []  # unpaid → not a service yet
    db = SessionLocal()
    from datetime import timedelta
    from core.time import utcnow
    db.query(Order).filter_by(reference=o["reference"]).one().reserved_until = utcnow() - timedelta(minutes=1)
    db.commit()
    db.close()
    assert user_client.get(f"/api/progress/{o['reference']}").json()["status"] == "cancelled"
    assert user_client.get(f"/api/proxies/{catalog['proxy']}").json()["in_stock"] is True


def test_allowed_ips(user_client, paystack, catalog):
    credit_wallet(user_client, paystack, 1000)
    user_client.post("/api/orders", json={"service_type": "proxy", "item_id": catalog["proxy_ip"]})
    sid = user_client.get("/api/my-services/proxies").json()[0]["id"]
    assert user_client.put(f"/api/my-services/proxies/{sid}/allowed-ips", json={"allowed_ips": ["not-an-ip"]}).status_code == 422
    r = user_client.put(f"/api/my-services/proxies/{sid}/allowed-ips", json={"allowed_ips": ["41.90.1.2", "102.0.0.0/16"]})
    assert r.status_code == 200 and r.json()["allowed_ips"] == ["41.90.1.2", "102.0.0.0/16"]


def test_admin_product_crud_and_order_filters(admin_client, user_client, catalog):
    ke = next(c for c in admin_client.get("/api/admin/countries").json() if c["iso_code"] == "KE")
    r = admin_client.post("/api/admin/rdp-plans", json={"name": "Linux Box", "country_id": ke["id"], "os_family": "linux",
                                                      "os_name": "Ubuntu 24.04", "cpu_cores": 1, "ram_gb": 2, "storage_gb": 40,
                                                      "duration_days": 30, "price": 150000, "stock": 0})
    assert r.status_code == 201 and r.json()["in_stock"] is False
    pid = r.json()["id"]
    assert user_client.post("/api/orders", json={"service_type": "rdp", "item_id": pid}).status_code == 409
    assert admin_client.patch(f"/api/admin/rdp-plans/{pid}", json={"stock": 3, "price": 140000}).json()["stock"] == 3
    assert admin_client.get("/api/admin/proxy-products", params={"status": "inactive"}).json()["items"][0]["notes"] == "secret note"
    assert user_client.get("/api/admin/proxy-products").status_code == 403
    # ordered product is archived, not deleted
    user_client.post("/api/orders", json={"service_type": "rdp", "item_id": pid})
    assert "archived" in admin_client.delete(f"/api/admin/rdp-plans/{pid}").json()["detail"]
    assert admin_client.delete(f"/api/admin/proxy-products/{catalog['proxy_off']}").json()["detail"] == "Deleted"
    assert admin_client.get("/api/admin/orders", params={"service_type": "rdp"}).json()["total"] == 1
    assert admin_client.get("/api/admin/orders", params={"service_type": "proxy"}).json()["total"] == 0
    stats = admin_client.get("/api/admin/stats").json()
    assert stats["rdp_plans_active"] == 1 and stats["proxy_provider"] == "manual"


def test_service_term_end_completes_order(user_client, admin_client, paystack, catalog):
    from datetime import timedelta
    from core.time import utcnow
    credit_wallet(user_client, paystack, 1000)
    ref = user_client.post("/api/orders", json={"service_type": "proxy", "item_id": catalog["proxy"]}).json()["reference"]
    oid = _order_id(admin_client, ref)
    admin_client.put(f"/api/admin/proxy-orders/{oid}/delivery", json={"host": "203.0.113.9", "port": 8080, "username": "u", "password": "p"})
    admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "processing"})
    admin_client.patch(f"/api/admin/orders/{oid}/status", json={"status": "active"})
    db = SessionLocal()
    db.query(ProxyOrder).one().expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    db.close()
    assert admin_client.post("/api/admin/maintenance/run").json()["ended_terms"] == 1
    assert user_client.get(f"/api/progress/{ref}").json()["status"] == "completed"
    svc = user_client.get("/api/my-services/proxies").json()[0]
    assert svc["service_status"] == "expired"
    assert user_client.get(f"/api/my-services/proxies/{svc['id']}/credentials").status_code == 409
