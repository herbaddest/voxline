"""M-Pesa payments through Palpluss: STK Push, verification, callbacks, idempotency, orders, wallet, errors.

The Palpluss API is replaced by tests.conftest.FakePalpluss (shapes from docs.palpluss.com). No real money moves.
"""
import base64
import time
from datetime import timedelta

import pytest

from core.config import settings
from core.time import utcnow
from database import SessionLocal
from models.order import Order
from models.transaction import Transaction
from services import palpluss_service
from services.palpluss_service import mask_phone, normalize_phone, verify_signature
from tests.conftest import _client, credit_wallet, order_number, pack_id, register, sign

SECRET = "whsec_" + base64.b64encode(b"voxline-test-signing-secret-32by").decode()
WEBHOOK = "/api/payments/palpluss/webhook"


def topup(c, usd=5, phone="0712345678"):
    return c.post("/api/payments/palpluss/stk/topup", json={"pack_id": pack_id(usd), "phone": phone})


def status_of(c, ref):
    return c.get(f"/api/payments/palpluss/transactions/{ref}")


def balance(c) -> int:
    return c.get("/api/wallet").json()["balance"]


def db_tx(ref) -> Transaction:
    db = SessionLocal()
    try:
        return db.query(Transaction).filter_by(reference=ref).one()
    finally:
        db.close()


@pytest.fixture()
def signed(monkeypatch):
    monkeypatch.setattr(settings, "PALPLUSS_WEBHOOK_SECRET", SECRET)
    return SECRET


# ------------------------------------------------------------------ helpers / units
@pytest.mark.parametrize("raw,expected", [
    ("0712345678", "254712345678"), ("0112345678", "254112345678"), ("+254 712 345 678", "254712345678"),
    ("254712345678", "254712345678"), ("712345678", "254712345678"), ("0712-345-678", "254712345678"),
])
def test_phone_normalisation(raw, expected):
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize("raw", ["", "12345", "0812345678", "+255712345678", "07123456789", "abc0712345678"])
def test_invalid_phones_rejected(raw):
    with pytest.raises(Exception) as e:
        normalize_phone(raw)
    assert getattr(e.value, "status_code", None) == 422


def test_mask_phone():
    assert mask_phone("254712345678") == "2547****678"


def test_signature_matches_docs_algorithm_and_rotation():
    body = b'{"event":"transaction.updated"}'
    headers = sign(body, SECRET)
    assert verify_signature(body, headers, SECRET)
    assert not verify_signature(body + b" ", headers, SECRET)                      # body changed
    assert not verify_signature(body, {**headers, "webhook-id": "msg_2"}, SECRET)   # id changed
    assert not verify_signature(body, headers, "whsec_" + base64.b64encode(b"x" * 32).decode())  # wrong secret
    old = sign(body, SECRET, ts=int(time.time()) - 301)
    assert not verify_signature(body, old, SECRET)                                 # older than 5 minutes
    # after a rotation the header carries two signatures; either may match
    other = sign(body, "whsec_" + base64.b64encode(b"y" * 32).decode())
    both = {**headers, "webhook-signature": other["webhook-signature"] + " " + headers["webhook-signature"]}
    assert verify_signature(body, both, SECRET)
    assert not verify_signature(body, {k: v for k, v in headers.items() if k != "webhook-signature"}, SECRET)


def test_whole_shilling_rounding():
    from services import pricing
    assert pricing.whole_shillings(64950) == 65000 and pricing.whole_shillings(65000) == 65000
    assert pricing.whole_shillings(64901) == 65000


# ------------------------------------------------------------------ configuration
def test_not_configured_returns_503(user_client, monkeypatch):
    from services.palpluss_service import PalplussClient
    from main import app
    pid = pack_id(10)
    app.dependency_overrides[palpluss_service.get_client] = lambda: PalplussClient(api_key="")
    monkeypatch.setattr(settings, "PALPLUSS_API_KEY", "")
    try:
        r = user_client.post("/api/payments/palpluss/stk/topup", json={"pack_id": pid, "phone": "0712345678"})
        assert r.status_code == 503
        cfg = user_client.get("/api/payments/config").json()
        assert cfg["configured"] is False and cfg["gateway"] == "palpluss" and cfg["currency"] == "KES"
        assert "public_key" not in cfg   # nothing secret or provider-specific is exposed to the browser
    finally:
        app.dependency_overrides.pop(palpluss_service.get_client, None)


# ------------------------------------------------------------------ initiation
def test_topup_sends_exact_whole_shilling_kes_amount(user_client, palpluss):
    r = topup(user_client, 5, phone="+254 712 345 678")
    assert r.status_code == 201, r.text
    tx = r.json()
    req = palpluss.stk_requests[-1]
    # $5 at 129.90 = KES 649.50 → M-Pesa charges whole shillings → KES 650 (never "5" or USD as KES)
    assert req["amount"] == 650 and req["phone"] == "254712345678"
    assert req["accountReference"] == tx["reference"] and len(tx["reference"]) <= 12
    assert req["transactionDesc"] == "Voxline topup"
    assert req["callbackUrl"] == "https://voxline.test/api/payments/palpluss/webhook"
    assert "channelId" not in req   # default channel when PALPLUSS_CHANNEL_ID is empty
    assert (tx["status"], tx["amount"], tx["currency"], tx["amount_usd"], tx["fx_rate"]) == ("pending", 65000, "KES", 500, 129.9)
    assert tx["phone_masked"] == "2547****678" and tx["gateway"] == "palpluss" and tx["provider_status"] == "PENDING"
    assert balance(user_client) == 0          # nothing is credited from the STK response
    row = db_tx(tx["reference"])
    assert row.gateway_transaction_id == palpluss.by_ref(tx["reference"])["transactionId"]
    assert row.provider_checkout_id.startswith("ws_CO_") and row.phone == "254712345678"


def test_channel_id_is_sent_when_configured(user_client, palpluss):
    from main import app
    from services.palpluss_service import PalplussClient
    import httpx
    app.dependency_overrides[palpluss_service.get_client] = lambda: PalplussClient(
        api_key="pp_test_voxline", base_url="https://api.palpluss.com/v1", channel_id="8b3f1a2c-0000-0000-0000-000000000000",
        transport=httpx.MockTransport(palpluss.handler))
    assert topup(user_client).status_code == 201
    assert palpluss.stk_requests[-1]["channelId"] == "8b3f1a2c-0000-0000-0000-000000000000"


def test_pack_list_shows_the_exact_mpesa_total(client):
    pack_id(5)
    p5 = next(p for p in client.get("/api/wallet/packs").json() if p["credits"] == 500)
    assert (p5["price_kes"], p5["fee_amount"], p5["rounding"], p5["total"]) == (64950, 0, 50, 65000)


def test_quote_includes_mpesa_total(client):
    q = client.get("/api/orders/quote", params={"service_type": "number", "number_service": "whatsapp",
                                                 "country": "KE", "mode": "activation"}).json()
    assert (q["total"], q["price_kes"], q["mpesa_total"], q["mpesa_rounding"]) == (500, 64950, 65000, 50)


# ------------------------------------------------------------------ outcomes
def test_success_credits_once_with_full_record(user_client, palpluss):
    ref = credit_wallet(user_client, palpluss, 10)
    assert balance(user_client) == 1000
    for _ in range(3):   # repeated polls never credit again
        assert status_of(user_client, ref).json()["status"] == "success"
    assert balance(user_client) == 1000
    ledger = user_client.get("/api/wallet/ledger").json()
    assert ledger["total"] == 1 and ledger["items"][0]["reference"] == f"DEP-{ref}"
    tx = user_client.get("/api/wallet/transactions").json()["items"][0]
    assert (tx["amount"], tx["amount_paid"], tx["currency"], tx["amount_usd"], tx["fx_rate"]) == (129900, 129900, "KES", 1000, 129.9)
    assert tx["paid_at"] and tx["status"] == "success"
    assert tx["mpesa_receipt"] is None   # polling only: GET /transactions documents no receipt (callbacks carry it)
    notes = user_client.get("/api/account/notifications").json()["items"]
    assert any("credits was added" in n["body"] for n in notes)


@pytest.mark.parametrize("provider_status,code,expected,text", [
    ("FAILED", "1", "failed", "Not enough money"),
    ("CANCELLED", "1032", "cancelled", "cancelled"),
    ("EXPIRED", "1037", "abandoned", "could not be reached"),
    ("REVERSED", None, "failed", None),
])
def test_unsuccessful_payments_add_nothing(user_client, palpluss, provider_status, code, expected, text):
    ref = topup(user_client).json()["reference"]
    palpluss.settle(ref, provider_status, result_code=code)
    tx = status_of(user_client, ref).json()
    assert tx["status"] == expected
    if text:
        assert text in tx["gateway_response"]
    assert balance(user_client) == 0
    assert user_client.get("/api/wallet/ledger").json()["total"] == 0


@pytest.mark.parametrize("provider_status", ["PENDING", "PROCESSING"])
def test_pending_stays_pending(user_client, palpluss, provider_status):
    ref = topup(user_client).json()["reference"]
    palpluss.settle(ref, provider_status)
    assert status_of(user_client, ref).json()["status"] == "pending"
    assert balance(user_client) == 0
    palpluss.settle(ref, "SUCCESS")          # …and is credited once it completes
    assert status_of(user_client, ref).json()["status"] == "success" and balance(user_client) == 500


def test_status_checks_are_throttled(user_client, palpluss, monkeypatch):
    monkeypatch.setattr(palpluss_service, "POLL_MIN_INTERVAL", 60)
    ref = topup(user_client).json()["reference"]
    for _ in range(5):
        status_of(user_client, ref)
    assert palpluss.get_calls == 1


def test_wrong_amount_is_not_credited(user_client, palpluss):
    ref = topup(user_client).json()["reference"]
    palpluss.settle(ref, amount=1)
    tx = status_of(user_client, ref).json()
    assert tx["status"] == "failed" and "didn't match" in tx["gateway_response"] and balance(user_client) == 0


def test_decimal_underpayment_is_not_credited(user_client, palpluss):
    ref = topup(user_client).json()["reference"]
    palpluss.settle(ref, amount=649.5)
    assert status_of(user_client, ref).json()["status"] == "failed" and balance(user_client) == 0


def test_wrong_currency_or_type_is_not_credited(user_client, palpluss):
    ref = topup(user_client).json()["reference"]
    palpluss.settle(ref, currency="USD")
    assert status_of(user_client, ref).json()["status"] == "failed"
    ref2 = topup(user_client).json()["reference"]
    palpluss.settle(ref2, type="B2C")
    assert status_of(user_client, ref2).json()["status"] == "failed"
    assert balance(user_client) == 0


def test_result_for_another_reference_is_ignored(user_client, palpluss):
    ref = topup(user_client).json()["reference"]
    palpluss.settle(ref, accountReference="VXP-OTHER123")
    assert status_of(user_client, ref).json()["status"] == "pending" and balance(user_client) == 0


def test_reused_mpesa_receipt_never_credits_twice(user_client, palpluss):
    palpluss.receipt_in_get = True
    ref1 = credit_wallet(user_client, palpluss, 5)
    receipt = db_tx(ref1).mpesa_receipt
    ref2 = topup(user_client).json()["reference"]
    palpluss.settle(ref2)
    palpluss.by_ref(ref2)["mpesa_receipt"] = receipt   # API reports the same receipt again
    tx = status_of(user_client, ref2).json()
    assert tx["status"] == "failed" and "already used" in tx["gateway_response"]
    assert balance(user_client) == 500


def test_test_mode_success_is_not_credited_in_production(user_client, palpluss, monkeypatch):
    palpluss.livemode = False
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    ref = topup(user_client).json()["reference"]
    palpluss.settle(ref)
    tx = status_of(user_client, ref).json()
    assert tx["status"] == "failed" and tx["livemode"] is False and "test-mode" in tx["gateway_response"]
    assert balance(user_client) == 0
    monkeypatch.setattr(settings, "PALPLUSS_ALLOW_TEST_MODE", True)     # supervised trial switch
    ref2 = topup(user_client).json()["reference"]
    palpluss.settle(ref2)
    assert status_of(user_client, ref2).json()["status"] == "success" and balance(user_client) == 500


def test_test_mode_success_is_credited_outside_production(user_client, palpluss):
    palpluss.livemode = False
    credit_wallet(user_client, palpluss, 5)
    assert balance(user_client) == 500


# ------------------------------------------------------------------ references & access
def test_unknown_or_foreign_reference(user_client, palpluss):
    assert status_of(user_client, "VXP-NOPE0000").status_code == 404
    ref = topup(user_client).json()["reference"]
    other = _client()
    register(other, email="bob@example.com", name="Bob")
    assert status_of(other, ref).status_code == 404
    assert _client().get(f"/api/payments/palpluss/transactions/{ref}").status_code == 401


# ------------------------------------------------------------------ callbacks
def test_signed_callback_credits_once_despite_duplicates(user_client, palpluss, signed):
    ref = topup(user_client).json()["reference"]
    palpluss.settle(ref)
    body = palpluss.callback_body(ref)
    anon = _client()
    for _ in range(3):   # retries carry the same webhook-id; processing happens once
        r = anon.post(WEBHOOK, content=body, headers=sign(body, signed, msg_id="msg_dup"))
        assert r.status_code == 200, r.text
    assert balance(user_client) == 500
    assert user_client.get("/api/wallet/ledger").json()["total"] == 1
    assert db_tx(ref).mpesa_receipt.startswith("TEST")


def test_callback_signature_required_when_secret_set(user_client, palpluss, signed):
    ref = topup(user_client).json()["reference"]
    palpluss.settle(ref)
    body = palpluss.callback_body(ref)
    anon = _client()
    assert anon.post(WEBHOOK, content=body).status_code == 400                             # unsigned
    bad = sign(body, "whsec_" + base64.b64encode(b"z" * 32).decode())
    assert anon.post(WEBHOOK, content=body, headers=bad).status_code == 400                 # wrong secret
    stale = sign(body, signed, ts=int(time.time()) - 3600)
    assert anon.post(WEBHOOK, content=body, headers=stale).status_code == 400               # replayed later
    tampered = sign(body, signed)
    assert anon.post(WEBHOOK, content=body.replace(b'"STK"', b'"B2C"'), headers=tampered).status_code == 400
    assert balance(user_client) == 0


def test_callback_body_is_never_trusted_on_its_own(user_client, palpluss, signed):
    """A (validly signed) callback saying SUCCESS while the API still says PENDING credits nothing."""
    ref = topup(user_client).json()["reference"]
    body = palpluss.callback_body(ref, status="SUCCESS")
    r = _client().post(WEBHOOK, content=body, headers=sign(body, signed))
    assert r.status_code == 503   # non-2xx → Palpluss retries later
    assert balance(user_client) == 0 and db_tx(ref).status.value == "pending"


def test_unsigned_callback_without_secret_still_verified_with_api(user_client, palpluss):
    ref = topup(user_client).json()["reference"]
    palpluss.settle(ref, "FAILED")
    forged = palpluss.callback_body(ref, status="SUCCESS")
    assert _client().post(WEBHOOK, content=forged).status_code == 200
    assert db_tx(ref).status.value == "failed" and balance(user_client) == 0


def test_failed_and_cancelled_callbacks(user_client, palpluss, signed):
    ref = topup(user_client).json()["reference"]
    palpluss.settle(ref, "CANCELLED")
    body = palpluss.callback_body(ref)
    assert _client().post(WEBHOOK, content=body, headers=sign(body, signed)).status_code == 200
    assert db_tx(ref).status.value == "cancelled" and balance(user_client) == 0


def test_callback_for_unknown_transaction_and_test_event(palpluss, signed):
    body = b'{"event":"transaction.updated","event_type":"transaction.success","transaction":{"id":"00000000-0000-0000-0000-000000000000","external_reference":"VXP-UNKNOWN1"}}'
    assert _client().post(WEBHOOK, content=body, headers=sign(body, signed)).status_code == 200
    test = b'{"event":"webhook.test","event_type":"webhook.test","message":"hi","domain":"voxline.test"}'
    r = _client().post(WEBHOOK, content=test, headers=sign(test, signed))
    assert r.status_code == 200 and r.json()["test"] is True
    assert _client().post(WEBHOOK, content=b"not json", headers=sign(b"not json", signed)).status_code == 400


def test_callback_matches_by_reference_when_stk_response_was_lost(user_client, palpluss, signed):
    palpluss.network_error = True
    r = topup(user_client)
    assert r.status_code == 502
    ref = user_client.get("/api/wallet/transactions").json()["items"][0]["reference"]
    assert db_tx(ref).status.value == "pending" and db_tx(ref).gateway_transaction_id is None
    # Palpluss did create it (we just never got the answer): simulate the transaction on its side
    palpluss.network_error = False
    import uuid
    tx_id = str(uuid.uuid4())
    palpluss.transactions[tx_id] = {"transactionId": tx_id, "type": "STK", "status": "PENDING", "amount": 650, "currency": "KES",
                                    "phone": "254712345678", "accountReference": ref, "transactionDesc": "Voxline topup",
                                    "providerRequestId": "r", "providerCheckoutId": "ws_CO_x", "createdAt": "", "updatedAt": ""}
    palpluss.settle(ref)
    body = palpluss.callback_body(ref)
    assert _client().post(WEBHOOK, content=body, headers=sign(body, signed)).status_code == 200
    assert db_tx(ref).status.value == "success" and db_tx(ref).gateway_transaction_id == tx_id
    assert balance(user_client) == 500


def test_webhook_is_csrf_exempt_and_public(palpluss):
    c = _client()
    c.headers.pop("X-Requested-With")
    assert c.post(WEBHOOK, content=b'{"event":"webhook.test"}').status_code == 200


# ------------------------------------------------------------------ checkout errors
def test_invalid_phone_never_reaches_palpluss(user_client, palpluss):
    r = topup(user_client, phone="12345")
    assert r.status_code == 422 and palpluss.stk_requests == []


@pytest.mark.parametrize("http,code,expected,text", [
    (400, "INVALID_PHONE", 400, "valid Safaricom"),
    (429, "STK_RATE_LIMITED", 429, "41 seconds"),
    (402, "INSUFFICIENT_SERVICE_BALANCE", 503, "temporarily unavailable"),
    (401, "INVALID_API_KEY", 503, "temporarily unavailable"),
    (400, "NO_DEFAULT_CHANNEL", 503, "temporarily unavailable"),
    (500, "INTERNAL", 502, "couldn't start"),
])
def test_palpluss_errors_are_reported_and_recorded(user_client, palpluss, http, code, expected, text):
    palpluss.next_error = (http, code)
    r = topup(user_client)
    assert r.status_code == expected and text in r.json()["detail"]
    tx = user_client.get("/api/wallet/transactions").json()["items"][0]
    assert tx["status"] == "failed" and balance(user_client) == 0


def test_network_error_keeps_payment_pending_then_abandons(user_client, palpluss):
    palpluss.network_error = True
    assert topup(user_client).status_code == 502
    ref = user_client.get("/api/wallet/transactions").json()["items"][0]["reference"]
    assert db_tx(ref).status.value == "pending"
    db = SessionLocal()
    t = db.query(Transaction).filter_by(reference=ref).one()
    t.created_at = utcnow() - timedelta(minutes=20)
    db.commit()
    from services.palpluss_service import PalplussClient
    import httpx
    out = palpluss_service.reconcile_pending(db, PalplussClient(api_key="pp_test_voxline", base_url="https://api.palpluss.com/v1",
                                                                 transport=httpx.MockTransport(palpluss.handler)))
    db.close()
    assert out["abandoned"] == 1 and db_tx(ref).status.value == "abandoned"


def test_double_submit_is_refused(user_client, palpluss, monkeypatch):
    monkeypatch.setattr(palpluss_service, "DOUBLE_SUBMIT_WINDOW", 20)
    assert topup(user_client).status_code == 201
    r = topup(user_client)
    assert r.status_code == 409 and "few seconds ago" in r.json()["detail"]
    assert len(palpluss.stk_requests) == 1


def test_amount_above_mpesa_limit_is_refused(user_client, palpluss, monkeypatch):
    monkeypatch.setattr(settings, "PALPLUSS_MAX_STK_KES", 150_000)
    r = topup(user_client, 2000)   # $2,000 ≈ KES 259,800
    assert r.status_code == 400 and "150,000" in r.json()["detail"] and palpluss.stk_requests == []


def test_amount_below_mpesa_minimum_is_refused(user_client, palpluss, monkeypatch):
    # Real packs never go below KES 10, so raise the floor above the $5 pack (KES 650) to exercise the check.
    from services import palpluss_service
    assert palpluss_service.MIN_STK_KES == 10   # documented Palpluss minimum
    monkeypatch.setattr(palpluss_service, "MIN_STK_KES", 1000)
    r = topup(user_client, 5)
    assert r.status_code == 400 and "smallest M-Pesa payment is KES 1000" in r.json()["detail"]
    assert palpluss.stk_requests == []


def test_unavailable_pack(user_client, palpluss):
    r = user_client.post("/api/payments/palpluss/stk/topup", json={"pack_id": 99999, "phone": "0712345678"})
    assert r.status_code == 404


# ------------------------------------------------------------------ orders
def _order_pay(c, ref, phone="0712345678"):
    return c.post("/api/payments/palpluss/stk/order", json={"order_reference": ref, "phone": phone})


def test_order_paid_by_mpesa_activates_after_verification(user_client, palpluss):
    o = order_number(user_client, pay_now=False).json()
    assert o["status"] == "pending"
    r = _order_pay(user_client, o["reference"])
    assert r.status_code == 201, r.text
    tx = r.json()
    req = palpluss.stk_requests[-1]
    assert req["amount"] == 650 and req["transactionDesc"] == "Voxline order"
    assert tx["order_reference"] == o["reference"] and tx["amount_usd"] == 500 and tx["purpose"] == "order_payment"
    # prompt sent, not yet paid → order untouched
    assert user_client.get(f"/api/progress/{o['reference']}").json()["payment_status"] == "unpaid"
    palpluss.settle(tx["reference"])
    assert status_of(user_client, tx["reference"]).json()["status"] == "success"
    order = user_client.get(f"/api/progress/{o['reference']}").json()
    assert (order["payment_status"], order["status"], order["payment_method"]) == ("paid", "active", "mpesa")
    assert balance(user_client) == 0   # credits added by the payment were used by the order
    refs = [e["reference"] for e in user_client.get("/api/wallet/ledger").json()["items"]]
    assert refs == [f"PAY-{o['reference']}", f"DEP-{tx['reference']}"]
    for _ in range(2):   # duplicates never pay twice
        status_of(user_client, tx["reference"])
    assert balance(user_client) == 0 and user_client.get("/api/wallet/ledger").json()["total"] == 2


def test_failed_order_payment_never_activates(user_client, palpluss):
    o = order_number(user_client, pay_now=False).json()
    tx = _order_pay(user_client, o["reference"]).json()
    palpluss.settle(tx["reference"], "FAILED")
    status_of(user_client, tx["reference"])
    order = user_client.get(f"/api/progress/{o['reference']}").json()
    assert (order["payment_status"], order["status"]) == ("unpaid", "pending")
    assert balance(user_client) == 0
    # the customer can try again on the same reserved order
    tx2 = _order_pay(user_client, o["reference"]).json()
    palpluss.settle(tx2["reference"])
    status_of(user_client, tx2["reference"])
    assert user_client.get(f"/api/progress/{o['reference']}").json()["payment_status"] == "paid"


def test_payment_for_cancelled_order_stays_as_credits(user_client, palpluss):
    o = order_number(user_client, pay_now=False).json()
    tx = _order_pay(user_client, o["reference"]).json()
    assert user_client.post(f"/api/orders/{o['reference']}/cancel").status_code == 200
    palpluss.settle(tx["reference"])
    assert status_of(user_client, tx["reference"]).json()["status"] == "success"
    order = user_client.get(f"/api/progress/{o['reference']}").json()
    assert order["status"] == "cancelled" and order["payment_status"] == "unpaid"
    assert balance(user_client) == 500   # money received is never lost


def test_order_payment_errors(user_client, palpluss):
    assert _order_pay(user_client, "VX-NOPE").status_code == 404
    credit_wallet(user_client, palpluss, 10)
    o = order_number(user_client).json()          # paid with credits already
    assert o["payment_status"] == "paid"
    r = _order_pay(user_client, o["reference"])
    assert r.status_code == 409
    other = _client()
    register(other, email="bob@example.com", name="Bob")
    o2 = order_number(user_client, pay_now=False).json()
    assert _order_pay(other, o2["reference"]).status_code == 404


def test_expired_reservation_cannot_be_paid(user_client, palpluss):
    o = order_number(user_client, pay_now=False).json()
    db = SessionLocal()
    order = db.query(Order).filter_by(reference=o["reference"]).one()
    order.reserved_until = utcnow() - timedelta(minutes=1)
    db.commit()
    db.close()
    r = _order_pay(user_client, o["reference"])
    assert r.status_code == 409 and palpluss.stk_requests == []


# ------------------------------------------------------------------ cron reconciliation
def test_cron_reconciles_missed_callbacks(user_client, palpluss):
    import httpx
    from services.palpluss_service import PalplussClient
    ref = topup(user_client).json()["reference"]
    palpluss.settle(ref)
    db = SessionLocal()
    t = db.query(Transaction).filter_by(reference=ref).one()
    t.created_at = utcnow() - timedelta(minutes=2)
    db.commit()
    client = PalplussClient(api_key="pp_test_voxline", base_url="https://api.palpluss.com/v1",
                            transport=httpx.MockTransport(palpluss.handler))
    out = palpluss_service.reconcile_pending(db, client)
    db.close()
    assert out == {"checked": 1, "abandoned": 0}
    assert db_tx(ref).status.value == "success" and balance(user_client) == 500


def test_late_verified_success_after_local_timeout_still_credits(user_client, palpluss, signed):
    import httpx
    from services.palpluss_service import PalplussClient
    ref = topup(user_client).json()["reference"]
    db = SessionLocal()
    t = db.query(Transaction).filter_by(reference=ref).one()
    t.created_at = utcnow() - timedelta(minutes=20)
    db.commit()
    client = PalplussClient(api_key="pp_test_voxline", base_url="https://api.palpluss.com/v1",
                            transport=httpx.MockTransport(palpluss.handler))
    palpluss_service.reconcile_pending(db, client)
    db.close()
    assert db_tx(ref).status.value == "abandoned"
    palpluss.settle(ref)
    body = palpluss.callback_body(ref)
    assert _client().post(WEBHOOK, content=body, headers=sign(body, signed)).status_code == 200
    assert db_tx(ref).status.value == "success" and balance(user_client) == 500


# ------------------------------------------------------------------ admin
def test_admin_sees_provider_details_and_can_check(user_client, admin_client, palpluss):
    o = order_number(user_client, pay_now=False).json()
    palpluss.receipt_in_get = True   # if the API does return a receipt, it is stored
    tx = _order_pay(user_client, o["reference"], phone="0700000009").json()
    rows = admin_client.get("/api/admin/transactions").json()["items"]
    row = next(r for r in rows if r["reference"] == tx["reference"])
    assert (row["gateway"], row["status"], row["currency"], row["amount"], row["phone"]) == ("palpluss", "pending", "KES", 65000, "254700000009")
    assert row["user_email"] == "ann@example.com" and row["user_name"] == "Ann Wanjiru" and row["order_reference"] == o["reference"]
    assert row["gateway_transaction_id"] and row["provider_checkout_id"]
    palpluss.settle(tx["reference"])
    checked = admin_client.post(f"/api/admin/transactions/{row['id']}/check").json()
    assert checked["status"] == "success" and checked["mpesa_receipt"] and checked["processed_at"]
    # search by phone and by receipt
    assert admin_client.get("/api/admin/transactions", params={"q": "254700000009"}).json()["total"] == 1
    assert admin_client.get("/api/admin/transactions", params={"q": checked["mpesa_receipt"]}).json()["total"] == 1
    assert admin_client.get("/api/admin/transactions", params={"status": "success"}).json()["total"] == 1
    assert user_client.get(f"/api/progress/{o['reference']}").json()["status"] == "active"
    stats = admin_client.get("/api/admin/stats").json()
    assert stats["payments_configured"] is True and "paystack_configured" not in stats
    assert admin_client.post(f"/api/admin/transactions/{row['id']}/check").status_code == 200   # idempotent


def test_admin_check_requires_admin(user_client, palpluss):
    assert user_client.post("/api/admin/transactions/1/check").status_code == 403


def test_order_payment_record_links_order_and_customer(user_client, admin_client, palpluss):
    o = order_number(user_client, pay_now=False).json()
    tx = _order_pay(user_client, o["reference"]).json()
    palpluss.settle(tx["reference"])
    status_of(user_client, tx["reference"])
    order = next(x for x in admin_client.get("/api/admin/orders").json()["items"] if x["reference"] == o["reference"])
    assert order["payment_method"] == "mpesa" and order["payment_status"] == "paid"


def test_parallel_polls_and_callbacks_credit_exactly_once(user_client, palpluss, signed):
    from concurrent.futures import ThreadPoolExecutor
    ref = topup(user_client).json()["reference"]
    palpluss.settle(ref)
    body = palpluss.callback_body(ref)
    cookies = dict(user_client.cookies)

    def poll(_):
        c = _client()
        c.cookies.update(cookies)
        return status_of(c, ref).status_code

    def callback(i):
        return _client().post(WEBHOOK, content=body, headers=sign(body, signed, msg_id=f"msg_{i}")).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(lambda i: poll(i) if i % 2 else callback(i), range(16)))
    assert all(code == 200 for code in codes), codes
    assert balance(user_client) == 500
    assert user_client.get("/api/wallet/ledger").json()["total"] == 1


def test_unpaid_order_shows_exact_mpesa_total(user_client):
    o = order_number(user_client, pay_now=False).json()
    assert user_client.get(f"/api/progress/{o['reference']}").json()["mpesa_total"] == 65000
