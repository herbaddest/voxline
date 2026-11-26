"""Paystack integration (server-side only).

Security rules implemented here:
* The secret key never leaves the backend; it is read from PAYSTACK_SECRET_KEY.
* A deposit is credited only after the server itself verifies the transaction with Paystack
  (GET /transaction/verify/:reference) — never on a frontend "success" signal.
* Webhooks are authenticated with HMAC-SHA512 of the raw body using the secret key, and
  then re-verified against the Paystack API.
* Crediting is idempotent: the transaction row is locked, `processed_at` is set once, and the
  wallet ledger reference `DEP-<reference>` is unique in the database.
* Amount and currency returned by Paystack must match what we initialised.
* Order payments (purpose=order_payment) follow the same path: only after verification is the
  wallet credited and the order debited, so an order is never marked paid on an unverified charge.
"""
import hashlib
import hmac
import logging
from datetime import datetime

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.config import settings
from core.time import utcnow
from models.order import Order
from models.transaction import Transaction, TransactionPurpose, TransactionStatus
from models.user import User
from models.wallet import WalletEntryKind
from services import pricing, wallet_service
from services.notification_service import notify

log = logging.getLogger("voxline.paystack")


class PaystackNotConfigured(HTTPException):
    def __init__(self):
        super().__init__(status.HTTP_503_SERVICE_UNAVAILABLE,
                         "Paystack is not configured on this server. Set PAYSTACK_SECRET_KEY to enable deposits.")


class PaystackClient:
    def __init__(self, secret_key: str | None = None, base_url: str | None = None, transport: httpx.BaseTransport | None = None):
        self.secret_key = secret_key if secret_key is not None else settings.PAYSTACK_SECRET_KEY
        self.base_url = (base_url or settings.PAYSTACK_BASE_URL).rstrip("/")
        self._transport = transport

    def _client(self) -> httpx.Client:
        if not self.secret_key:
            raise PaystackNotConfigured()
        return httpx.Client(base_url=self.base_url, timeout=20, transport=self._transport,
                            headers={"Authorization": f"Bearer {self.secret_key}", "Content-Type": "application/json"})

    def initialize(self, email: str, amount_minor: int, currency: str, reference: str, callback_url: str, metadata: dict) -> dict:
        with self._client() as c:
            r = c.post("/transaction/initialize", json={
                "email": email, "amount": amount_minor, "currency": currency, "reference": reference,
                "callback_url": callback_url, "metadata": metadata,
            })
        body = r.json() if r.content else {}
        if r.status_code >= 400 or not body.get("status"):
            log.warning("Paystack initialize failed: %s %s", r.status_code, body)
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, body.get("message") or "Could not start Paystack payment")
        return body["data"]

    def verify(self, reference: str) -> dict:
        with self._client() as c:
            r = c.get(f"/transaction/verify/{reference}")
        body = r.json() if r.content else {}
        if r.status_code >= 400 or not body.get("status"):
            log.warning("Paystack verify failed: %s %s", r.status_code, body)
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, body.get("message") or "Could not verify payment with Paystack")
        return body["data"]


def get_client() -> PaystackClient:
    return PaystackClient()


def valid_webhook_signature(raw_body: bytes, signature: str | None, secret: str | None = None) -> bool:
    secret = secret if secret is not None else settings.PAYSTACK_SECRET_KEY
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, signature)


def initialize_deposit(db: Session, client: PaystackClient, user: User, amount_major: int) -> Transaction:
    if not settings.paystack_configured and not client.secret_key:
        raise PaystackNotConfigured()
    if amount_major < settings.MIN_DEPOSIT or amount_major > settings.MAX_DEPOSIT:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"Deposit must be between {settings.MIN_DEPOSIT} and {settings.MAX_DEPOSIT} {settings.CURRENCY}")
    from core.security import generate_reference
    amount_minor = amount_major * 100
    wallet = wallet_service.get_or_create_wallet(db, user.id)
    rate = pricing.current_rate(db)
    tx = Transaction(user_id=user.id, reference=generate_reference("VXD", 14), amount=amount_minor,
                     currency=wallet.currency, status=TransactionStatus.pending,
                     fx_rate=rate.usd_kes, amount_usd=pricing.to_usd(amount_minor, wallet.currency, rate))
    db.add(tx)
    db.flush()
    data = client.initialize(
        email=user.email, amount_minor=amount_minor, currency=wallet.currency, reference=tx.reference,
        callback_url=f"{settings.FRONTEND_URL.rstrip('/')}/wallet/callback",
        metadata={"user_id": user.id, "purpose": "wallet_deposit", "transaction_id": tx.id},
    )
    tx.authorization_url = data.get("authorization_url")
    tx.access_code = data.get("access_code")
    return tx


def initialize_order_payment(db: Session, client: PaystackClient, user: User, order: Order) -> Transaction:
    """Start a Paystack charge for exactly the order's KES amount (the order must be unpaid)."""
    if not settings.paystack_configured and not client.secret_key:
        raise PaystackNotConfigured()
    from core.security import generate_reference
    from services.orders import service as order_service
    order_service.ensure_payable(db, order)
    tx = Transaction(user_id=user.id, reference=generate_reference("VXP", 14), amount=order.amount, currency=order.currency,
                     status=TransactionStatus.pending, purpose=TransactionPurpose.order_payment, order_id=order.id,
                     fx_rate=order.fx_rate, amount_usd=order.price_usd)
    db.add(tx)
    db.flush()
    data = client.initialize(
        email=user.email, amount_minor=order.amount, currency=order.currency, reference=tx.reference,
        callback_url=f"{settings.FRONTEND_URL.rstrip('/')}/wallet/callback",
        metadata={"user_id": user.id, "purpose": "order_payment", "transaction_id": tx.id, "order_reference": order.reference},
    )
    tx.authorization_url = data.get("authorization_url")
    tx.access_code = data.get("access_code")
    return tx


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def apply_verification(db: Session, reference: str, data: dict) -> Transaction | None:
    """Apply a Paystack verify payload to our transaction. Safe to call any number of times."""
    tx = db.scalar(select(Transaction).where(Transaction.reference == reference).with_for_update())
    if tx is None:
        log.warning("Paystack verification for unknown reference %s", reference)
        return None
    if tx.processed_at is not None or tx.status == TransactionStatus.success:
        return tx  # already credited — idempotent

    gw_status = (data.get("status") or "").lower()
    tx.gateway_response = (data.get("gateway_response") or "")[:255] or None
    tx.channel = data.get("channel")
    tx.gateway_transaction_id = str(data.get("id")) if data.get("id") is not None else None
    tx.raw_payload = {k: data.get(k) for k in ("id", "status", "reference", "amount", "currency", "channel", "paid_at", "gateway_response")}

    if gw_status == "success":
        if int(data.get("amount") or 0) != tx.amount or (data.get("currency") or "").upper() != tx.currency.upper():
            tx.status = TransactionStatus.failed
            tx.gateway_response = "Amount/currency mismatch — not credited. Contact support."
            log.error("Paystack amount mismatch for %s: got %s %s", reference, data.get("amount"), data.get("currency"))
            return tx
        wallet = wallet_service.lock_wallet(db, tx.user_id)
        is_order = tx.purpose == TransactionPurpose.order_payment and tx.order_id is not None
        wallet_service.credit(db, wallet, tx.amount, WalletEntryKind.deposit, f"DEP-{tx.reference}",
                              "Paystack payment for an order" if is_order else "Wallet deposit via Paystack", transaction_id=tx.id)
        tx.status = TransactionStatus.success
        tx.paid_at = _parse_dt(data.get("paid_at")) or utcnow()
        tx.processed_at = utcnow()
        if is_order:
            _settle_order(db, tx)
        else:
            notify(db, tx.user_id, "payment", "Deposit received",
                   f"{tx.currency} {tx.amount / 100:,.2f} was added to your wallet (ref {tx.reference}).", "/wallet")
    elif gw_status in ("failed", "reversed"):
        tx.status = TransactionStatus.failed
    # "abandoned" (checkout opened but not completed), "ongoing", "pending", "processing":
    # leave as pending — Paystack may still complete it, and a later verify/webhook will credit it.
    return tx


def _settle_order(db: Session, tx: Transaction) -> None:
    """The verified funds are already in the wallet; now pay the order with them.

    If the order can no longer be paid (reservation expired, cancelled), the money simply stays in
    the customer's wallet — nothing is lost and nothing is marked paid that wasn't.
    """
    from services.orders import service as order_service
    try:
        with db.begin_nested():
            order_service.pay_order_after_gateway(db, tx.order_id, tx.reference)
    except HTTPException as exc:
        if isinstance(exc, order_service.ReservationExpired):
            # _expire ran inside the rolled-back savepoint; release the item for real.
            order = db.get(Order, tx.order_id)
            if order is not None and order.status.value == "pending":
                order_service.expire_stale_reservations(db)
        log.info("Paystack payment %s credited to wallet; order not settled: %s", tx.reference, exc.detail)
        notify(db, tx.user_id, "payment", "Payment received",
               f"{tx.currency} {tx.amount / 100:,.2f} was added to your wallet, but the order could not be completed "
               f"({exc.detail}) You can use the balance for a new order.", "/wallet")
