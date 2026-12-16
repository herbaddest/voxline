"""M-Pesa payments through Palpluss (server-side only).

Implements only what the official Palpluss docs (https://docs.palpluss.com, OpenAPI v1) describe:

* ``POST /payments/stk``      — send the M-Pesa PIN prompt (STK Push). ``PENDING`` only means the prompt was sent.
* ``GET  /transactions/{id}`` — the authoritative status of a transaction.
* Callbacks: Palpluss POSTs ``{"event": "transaction.updated", "event_type", "transaction": {...}}`` to the
  ``callbackUrl`` sent with each request, retrying up to 4 times on a non-2xx answer. When the callback's
  domain is registered in the console, each callback carries Standard Webhooks headers (``webhook-id``,
  ``webhook-timestamp``, ``webhook-signature`` = base64 HMAC-SHA256 of ``{id}.{timestamp}.{raw body}``).
* Auth: HTTP Basic, API key as the username and an empty password. Envelope ``{success, data, requestId}``
  or ``{success: false, error: {message, code, details}, requestId}`` (specific code in ``error.details.code``).

Money rules enforced here:
* The API key never leaves the backend (PALPLUSS_API_KEY).
* Nothing is credited from the STK response, a callback body or a browser signal. Every result is fetched
  again with ``GET /transactions/{id}`` and must be SUCCESS, for our reference, in KES, for exactly the
  amount we asked for, before credits are added.
* Crediting is idempotent: the transaction row is locked, ``processed_at`` is set once, the ledger
  reference ``DEP-<reference>`` is unique, and the Palpluss transaction ID and the M-Pesa receipt are
  unique columns, so retries, duplicate callbacks and parallel polls can never credit twice.
* An order paid by M-Pesa is paid from the credits that payment added, in the same database transaction,
  so a failed, cancelled or unverified payment can never activate a service.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import re
import time
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal, InvalidOperation

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.config import settings
from core.time import utcnow
from models.order import Order, OrderStatus, PaymentStatus
from models.transaction import Transaction, TransactionPurpose, TransactionStatus
from models.user import User
from models.wallet import WalletEntryKind
from services import pricing, wallet_service
from services.notification_service import notify

log = logging.getLogger("voxline.palpluss")

GATEWAY = "palpluss"
CHANNEL = "mpesa"
REQUEST_TIMEOUT = 15.0          # seconds, STK initiation
STATUS_TIMEOUT = 6.0            # seconds: callbacks must be answered within 8 s
MIN_STK_KES = 10                # Palpluss minimum transaction amount (docs: "Minimum: 10 KES")
POLL_MIN_INTERVAL = 8           # seconds between status queries for one transaction (rate limit: 60/min/key)
DOUBLE_SUBMIT_WINDOW = 20       # seconds: a second prompt for the same thing within this window is refused
GIVE_UP_AFTER = timedelta(minutes=15)   # no final answer by then → abandoned (a later verified success still credits)
SIGNATURE_TOLERANCE = 300       # seconds, as in the docs

TERMINAL_STATUS = {
    "SUCCESS": TransactionStatus.success,
    "FAILED": TransactionStatus.failed,
    "REVERSED": TransactionStatus.failed,
    "CANCELLED": TransactionStatus.cancelled,
    "EXPIRED": TransactionStatus.abandoned,
}
OPEN_STATUS = {"PENDING", "PROCESSING"}

# M-Pesa result codes (Palpluss webhooks guide + Safaricom) → wording for customers.
RESULT_TEXT = {
    "1": "Not enough money in the M-Pesa account.",
    "17": "M-Pesa declined the payment (risk limit). Try again later.",
    "20": "Too many M-Pesa requests. Wait a minute and try again.",
    "1032": "The M-Pesa prompt was cancelled on the phone.",
    "1037": "The phone could not be reached. Make sure it is on and has signal, then try again.",
    "1019": "The M-Pesa prompt expired before it was completed.",
    "2001": "The M-Pesa PIN entered was wrong.",
}

# Palpluss error codes (docs → Errors) → wording for customers. Anything else gets a generic message.
ERROR_TEXT = {
    "INVALID_PHONE": "That phone number isn't a valid Safaricom M-Pesa number.",
    "STK_RATE_LIMITED": "Too many payment prompts were sent to this number. Wait a minute and try again.",
    "STK_TEMP_BANNED": "M-Pesa payments are paused for a short while. Please try again later.",
    "TRANSACTION_HEALTH_BLOCKED": "M-Pesa payments are paused for a short while. Please try again later.",
    "RATE_LIMIT_EXCEEDED": "M-Pesa is busy right now. Please try again in a minute.",
}
MERCHANT_SIDE = {"INVALID_API_KEY", "AUTH_HEADER_INVALID", "API_KEY_EXPIRED", "IP_NOT_ALLOWED", "TENANT_INACTIVE",
                 "NO_PAYMENT_CHANNELS", "NO_DEFAULT_CHANNEL", "CHANNEL_NOT_FOUND", "INSUFFICIENT_SERVICE_BALANCE",
                 "INSUFFICIENT_SCOPE", "NOT_AVAILABLE_IN_TEST_MODE"}


# ----------------------------------------------------------------------------- errors
class PalplussNotConfigured(HTTPException):
    def __init__(self):
        super().__init__(status.HTTP_503_SERVICE_UNAVAILABLE,
                         "M-Pesa payments are not available right now. Please try again later.")


class PalplussError(HTTPException):
    """A request to Palpluss failed. `detail` is safe to show to customers; `code`/`request_id` are for logs."""

    def __init__(self, http_status: int, message: str, code: str | None = None, request_id: str | None = None,
                 retry_after: int | None = None, provider_status: int | None = None):
        super().__init__(http_status, message)
        self.code = code
        self.request_id = request_id
        self.retry_after = retry_after
        self.provider_status = provider_status


# ----------------------------------------------------------------------------- HTTP client
class PalplussClient:
    """Thin client for the documented Palpluss endpoints. `transport` lets tests swap in a fake API."""

    def __init__(self, api_key: str | None = None, base_url: str | None = None, channel_id: str | None = None,
                 transport: httpx.BaseTransport | None = None):
        self.api_key = (api_key if api_key is not None else settings.PALPLUSS_API_KEY).strip()
        self.base_url = (base_url or settings.PALPLUSS_BASE_URL).rstrip("/")
        self.channel_id = (channel_id if channel_id is not None else settings.PALPLUSS_CHANNEL_ID).strip() or None
        self._transport = transport

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _client(self, timeout: float) -> httpx.Client:
        if not self.api_key:
            raise PalplussNotConfigured()
        # Basic auth with the key as username and an empty password: "Authorization: Basic base64(key:)".
        return httpx.Client(base_url=self.base_url, timeout=timeout, transport=self._transport,
                            auth=httpx.BasicAuth(self.api_key, ""),
                            headers={"Accept": "application/json", "User-Agent": "voxline-backend"})

    def _call(self, method: str, path: str, timeout: float, json: dict | None = None) -> dict:
        try:
            with self._client(timeout) as c:
                r = c.request(method, path, json=json)
        except httpx.HTTPError as e:
            log.warning("Palpluss %s %s unreachable: %s", method, path, e)
            raise PalplussError(status.HTTP_502_BAD_GATEWAY, "We couldn't reach M-Pesa. Please try again.",
                                code="NETWORK_ERROR") from e
        try:
            body = r.json() if r.content else {}
        except ValueError:
            body = {}
        if r.status_code < 400 and body.get("success") is True and isinstance(body.get("data"), dict):
            return body["data"]
        raise _error_from(r, body)

    def stk_push(self, *, amount: int, phone: str, account_reference: str, transaction_desc: str,
                 callback_url: str) -> dict:
        payload = {"amount": amount, "phone": phone, "accountReference": account_reference,
                   "transactionDesc": transaction_desc, "callbackUrl": callback_url}
        if self.channel_id:
            payload["channelId"] = self.channel_id
        return self._call("POST", "/payments/stk", REQUEST_TIMEOUT, json=payload)

    def get_transaction(self, transaction_id: str) -> dict:
        return self._call("GET", f"/transactions/{transaction_id}", STATUS_TIMEOUT)


def _error_from(r: httpx.Response, body: dict) -> PalplussError:
    err = body.get("error") if isinstance(body.get("error"), dict) else {}
    details = err.get("details") if isinstance(err.get("details"), dict) else {}
    # Docs: error.code is "HTTP_<status>" and the specific code is in error.details.code; some examples put the
    # specific code in error.code directly. Accept both.
    code = details.get("code") if isinstance(details.get("code"), str) else None
    if not code or code.startswith("HTTP_"):
        code = err.get("code") or f"HTTP_{r.status_code}"
    extra = details.get("details") if isinstance(details.get("details"), dict) else details
    retry_after = extra.get("retryAfterSeconds") if isinstance(extra, dict) else None
    request_id = body.get("requestId")
    log.warning("Palpluss error %s %s (request %s): %s", r.status_code, code, request_id, err.get("message"))

    if code in MERCHANT_SIDE or r.status_code in (401, 402, 403):
        # Problem with our account/configuration — the customer can't fix it; admins see the code in the logs.
        return PalplussError(status.HTTP_503_SERVICE_UNAVAILABLE,
                             "M-Pesa payments are temporarily unavailable. Please try again later.",
                             code, request_id, provider_status=r.status_code)
    message = ERROR_TEXT.get(code)
    if r.status_code == 429:
        message = message or "Too many payment attempts. Please wait a minute and try again."
        if retry_after:
            message += f" (try again in about {int(retry_after)} seconds)"
        return PalplussError(status.HTTP_429_TOO_MANY_REQUESTS, message, code, request_id, retry_after, r.status_code)
    if r.status_code == 404:
        return PalplussError(status.HTTP_404_NOT_FOUND, "Payment not found at M-Pesa.", code, request_id,
                             provider_status=404)
    if r.status_code < 500 and message:
        return PalplussError(status.HTTP_400_BAD_REQUEST, message, code, request_id, provider_status=r.status_code)
    return PalplussError(status.HTTP_502_BAD_GATEWAY, "M-Pesa couldn't start the payment. Please try again.",
                         code, request_id, provider_status=r.status_code)


def get_client() -> PalplussClient:
    return PalplussClient()


# ----------------------------------------------------------------------------- helpers
_PHONE_RE = re.compile(r"^(?:\+?254|0)?([17]\d{8})$")


def normalize_phone(raw: str) -> str:
    """Kenyan mobile number → 2547XXXXXXXX / 2541XXXXXXXX (formats the docs accept: 07…, 01…, +254…, 254…)."""
    digits = re.sub(r"[\s\-().]", "", raw or "")
    m = _PHONE_RE.match(digits)
    if not m:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "Enter your M-Pesa phone number, for example 0712 345 678.")
    return "254" + m.group(1)


def mask_phone(phone: str | None) -> str | None:
    if not phone or len(phone) < 8:
        return phone
    return f"{phone[:4]}****{phone[-3:]}"


def verify_signature(raw_body: bytes, headers, secret: str, now: float | None = None) -> bool:
    """Standard Webhooks check exactly as in docs → Webhook signing (supports two signatures after a rotation)."""
    msg_id = headers.get("webhook-id")
    timestamp = headers.get("webhook-timestamp")
    signatures = headers.get("webhook-signature")
    if not (msg_id and timestamp and signatures and secret):
        return False
    try:
        if abs((now if now is not None else time.time()) - int(timestamp)) > SIGNATURE_TOLERANCE:
            return False
        key = base64.b64decode(secret.strip().removeprefix("whsec_"))
    except (ValueError, TypeError):
        return False
    signed = f"{msg_id}.{timestamp}.".encode() + raw_body
    expected = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    for part in signatures.split(" "):
        version, _, signature = part.partition(",")
        if version == "v1" and hmac.compare_digest(expected, signature):
            return True
    return False


@dataclass
class ProviderTx:
    """A Palpluss transaction in one shape. The docs use camelCase (API) and snake_case (callbacks)."""
    id: str | None
    status: str
    amount_minor: int | None
    currency: str | None
    reference: str | None
    type: str | None
    receipt: str | None
    result_code: str | None
    result_desc: str | None
    request_id: str | None
    checkout_id: str | None
    livemode: bool | None

    @classmethod
    def parse(cls, d: dict) -> "ProviderTx":
        def first(*keys):
            for k in keys:
                if d.get(k) is not None:
                    return d[k]
            return None

        amount = first("amount")
        try:
            amount_dec = Decimal(str(amount)) * 100 if amount is not None else None
            amount_minor = int(amount_dec) if amount_dec is not None and amount_dec == amount_dec.to_integral_value() else None
        except (InvalidOperation, ValueError):
            amount_minor = None
        live = first("livemode")
        result_code = first("resultCode", "result_code")
        return cls(
            id=_s(first("transactionId", "transaction_id", "id")),
            status=(_s(first("status")) or "").upper(),
            amount_minor=amount_minor,
            currency=(_s(first("currency")) or "").upper() or None,
            reference=_s(first("accountReference", "external_reference", "externalReference")),
            type=(_s(first("type")) or "").upper() or None,
            receipt=_s(first("mpesaReceipt", "mpesa_receipt")),
            result_code=_s(result_code),
            result_desc=_s(first("resultDesc", "result_desc", "resultDescription")),
            request_id=_s(first("providerRequestId", "provider_request_id")),
            checkout_id=_s(first("providerCheckoutId", "provider_checkout_id")),
            livemode=live if isinstance(live, bool) else None,
        )


def _s(v) -> str | None:
    return None if v is None else str(v)


def _new_reference(db: Session) -> str:
    from core.security import generate_reference
    for _ in range(10):
        ref = generate_reference("VXP", 8)   # "VXP-XXXXXXXX": 12 characters, the accountReference limit
        if not db.scalar(select(Transaction.id).where(Transaction.reference == ref)):
            return ref
    raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Could not allocate a payment reference")


def _kes_text(minor: int) -> str:
    return f"KES {minor / 100:,.0f}" if minor % 100 == 0 else f"KES {minor / 100:,.2f}"


# ----------------------------------------------------------------------------- starting a payment
def _start(db: Session, client: PalplussClient, user: User, *, purpose: TransactionPurpose, total: int, fee: int,
           credits: int, fx_rate, phone: str, desc: str, order: Order | None = None, pack_id: int | None = None) -> Transaction:
    if not client.configured:
        raise PalplussNotConfigured()
    msisdn = normalize_phone(phone)
    if total <= 0 or total % 100:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Invalid M-Pesa amount")
    if total < MIN_STK_KES * 100:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"The smallest M-Pesa payment is KES {MIN_STK_KES}. Top up credits instead and pay this order with credits.")
    if total > settings.PALPLUSS_MAX_STK_KES * 100:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"M-Pesa can take at most KES {settings.PALPLUSS_MAX_STK_KES:,} in one payment. Choose a smaller amount.")
    callback = settings.palpluss_callback_url
    if not callback.startswith("https://"):
        if settings.is_production:
            log.error("PALPLUSS callback URL must be public HTTPS, got %s", callback)
            raise PalplussNotConfigured()
        log.warning("Palpluss callback URL is not HTTPS (%s); results will only arrive by status checks", callback)

    recent = select(Transaction.id).where(
        Transaction.user_id == user.id, Transaction.gateway == GATEWAY, Transaction.status == TransactionStatus.pending,
        Transaction.created_at > utcnow() - timedelta(seconds=DOUBLE_SUBMIT_WINDOW))
    recent = recent.where(Transaction.order_id == order.id) if order else recent.where(Transaction.order_id.is_(None))
    if db.scalar(recent.limit(1)):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "A payment prompt was sent to your phone a few seconds ago. Complete it there, or wait a moment and try again.")

    tx = Transaction(user_id=user.id, reference=_new_reference(db), gateway=GATEWAY, channel=CHANNEL, purpose=purpose,
                     amount=total, currency=pricing.SETTLEMENT, status=TransactionStatus.pending, fx_rate=fx_rate,
                     amount_usd=credits, fee_amount=fee, credit_pack_id=pack_id, order_id=order.id if order else None,
                     phone=msisdn)
    db.add(tx)
    db.flush()   # the row exists (and is committed by the route) even if the request below fails

    try:
        data = client.stk_push(amount=total // 100, phone=msisdn, account_reference=tx.reference,
                               transaction_desc=desc, callback_url=callback)
    except PalplussError as e:
        if e.code == "NETWORK_ERROR":
            # We don't know whether the prompt went out. Keep it pending: a callback carrying our reference is
            # still matched and verified; otherwise it is closed as abandoned after GIVE_UP_AFTER.
            tx.gateway_response = "Waiting for M-Pesa (connection problem when sending the prompt)."
        else:
            tx.status = TransactionStatus.failed
            tx.provider_status = "REJECTED"
            tx.gateway_response = str(e.detail)[:255]
        raise

    p = ProviderTx.parse(data)
    tx.gateway_transaction_id = p.id
    tx.provider_status = p.status or "PENDING"
    tx.provider_request_id = p.request_id
    tx.provider_checkout_id = p.checkout_id
    tx.livemode = p.livemode if p.livemode is not None else True
    tx.gateway_response = f"M-Pesa prompt sent to {mask_phone(msisdn)}."
    tx.raw_payload = {"stk": {k: data.get(k) for k in ("transactionId", "status", "amount", "currency", "phone",
                                                        "accountReference", "transactionFee", "resultCode",
                                                        "resultDescription", "createdAt", "livemode")}}
    if p.amount_minor is not None and p.amount_minor != total:
        log.error("Palpluss STK %s echoed amount %s, expected %s", tx.reference, p.amount_minor, total)
    return tx


def start_topup(db: Session, client: PalplussClient, user: User, pack_id: int, phone: str) -> Transaction:
    """Buy a credit pack by M-Pesa: the KES equivalent at today's rate + fee, rounded up to whole shillings."""
    from models.credit_pack import CreditPack, valid_pack_credits
    if not client.configured:
        raise PalplussNotConfigured()
    pack = db.get(CreditPack, pack_id)
    if pack is None or not pack.is_active or not valid_pack_credits(pack.credits):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That credit pack is not available")
    wallet_service.get_or_create_wallet(db, user.id)
    q = pricing.topup_quote(pack.credits, pricing.current_rate(db))
    return _start(db, client, user, purpose=TransactionPurpose.wallet_deposit, total=q.total, fee=q.fee_amount,
                  credits=q.credits, fx_rate=q.rate.usd_kes, phone=phone, desc="Voxline topup", pack_id=pack.id)


def order_charge(db: Session, order: Order) -> tuple[int, int, int]:
    """(credits, fee, total KES cents) to pay `order` by M-Pesa: its frozen KES price + today's fee, whole shillings."""
    credits = wallet_service.order_credits(order)
    fee, _rounding, total = pricing.mpesa_total(order.price_kes, pricing.current_rate(db))
    return credits, fee, total


def start_order_payment(db: Session, client: PalplussClient, user: User, order_reference: str, phone: str) -> Transaction:
    """Pay one reserved order by M-Pesa. Nothing changes on the order until the payment is verified."""
    from services.orders import service as order_service
    if not client.configured:
        raise PalplussNotConfigured()
    order = order_service.get_user_order(db, user, order_reference, lock=True)
    try:
        order_service.ensure_payable(db, order)
    except order_service.ReservationExpired:
        db.commit()
        raise
    credits, fee, total = order_charge(db, order)
    return _start(db, client, user, purpose=TransactionPurpose.order_payment, total=total, fee=fee, credits=credits,
                  fx_rate=order.fx_rate, phone=phone, desc="Voxline order", order=order)


# ----------------------------------------------------------------------------- applying a verified result
def apply_result(db: Session, tx: Transaction, data: dict, receipt_hint: str | None = None) -> Transaction:
    """Apply a transaction fetched from ``GET /transactions/{id}``. `tx` must be locked (FOR UPDATE).

    Safe to call any number of times, from callbacks, customer polls and the cron job alike.
    """
    if tx.processed_at is not None or tx.status == TransactionStatus.success:
        return tx   # already credited — idempotent

    p = ProviderTx.parse(data)
    if not p.id or (tx.gateway_transaction_id and p.id != tx.gateway_transaction_id):
        log.error("Palpluss result for %s has transaction %s, expected %s", tx.reference, p.id, tx.gateway_transaction_id)
        return tx
    if (p.reference and p.reference != tx.reference) or (not tx.gateway_transaction_id and p.reference != tx.reference):
        # A row we never got a transaction ID for may only be linked when the provider confirms our reference.
        log.error("Palpluss transaction %s belongs to reference %s, not %s", p.id, p.reference, tx.reference)
        return tx

    tx.gateway_transaction_id = p.id
    tx.provider_status = p.status or tx.provider_status
    tx.result_code = p.result_code or tx.result_code
    tx.provider_request_id = p.request_id or tx.provider_request_id
    tx.provider_checkout_id = p.checkout_id or tx.provider_checkout_id
    if p.livemode is not None:
        tx.livemode = p.livemode
    raw = dict(tx.raw_payload or {})
    raw["verified"] = {k: data.get(k) for k in ("transactionId", "transaction_id", "status", "amount", "currency",
                                                "accountReference", "external_reference", "resultCode", "result_code",
                                                "resultDesc", "result_desc", "mpesa_receipt", "updatedAt", "updated_at",
                                                "livemode")}
    tx.raw_payload = raw

    new_status = TERMINAL_STATUS.get(p.status)
    if new_status is None:
        # PENDING / PROCESSING (or anything undocumented): not final, change nothing.
        if p.status == "PROCESSING":
            tx.gateway_response = "PIN entered. Waiting for M-Pesa to confirm…"
        return tx

    if new_status != TransactionStatus.success:
        tx.status = new_status
        tx.gateway_response = (RESULT_TEXT.get(p.result_code or "") or p.result_desc
                               or {TransactionStatus.cancelled: "The M-Pesa prompt was cancelled.",
                                   TransactionStatus.abandoned: "The M-Pesa prompt expired."}.get(new_status)
                               or "M-Pesa payment failed.")[:255]
        return tx

    # SUCCESS — check it is exactly what we asked for before any credit.
    problems = []
    if p.type and p.type != "STK":
        problems.append(f"type {p.type}")
    if (p.currency or pricing.SETTLEMENT) != tx.currency.upper():
        problems.append(f"currency {p.currency}")
    if p.amount_minor is None or p.amount_minor != tx.amount:
        problems.append(f"amount {data.get('amount')}")
    if p.result_code not in (None, "0"):
        problems.append(f"result code {p.result_code}")
    if problems:
        tx.status = TransactionStatus.failed
        tx.amount_paid = p.amount_minor
        tx.gateway_response = "Payment didn't match this order (" + ", ".join(problems) + "). Not credited — contact support."
        log.error("Palpluss mismatch on %s (%s): %s", tx.reference, p.id, problems)
        return tx
    if tx.livemode is False and settings.is_production and not settings.PALPLUSS_ALLOW_TEST_MODE:
        tx.status = TransactionStatus.failed
        tx.gateway_response = "Simulated (test-mode) payment. No credits are added on the live site."
        log.warning("Ignored test-mode Palpluss success for %s", tx.reference)
        return tx

    receipt = p.receipt or receipt_hint
    if receipt and db.scalar(select(Transaction.id).where(Transaction.mpesa_receipt == receipt, Transaction.id != tx.id)):
        tx.status = TransactionStatus.failed
        tx.gateway_response = f"M-Pesa receipt {receipt} was already used. Not credited — contact support."
        log.error("Duplicate M-Pesa receipt %s on %s", receipt, tx.reference)
        return tx

    order = None
    if tx.purpose == TransactionPurpose.order_payment and tx.order_id:
        # Lock order before wallet — the same order as paying with credits, so the two can't deadlock.
        order = db.scalar(select(Order).where(Order.id == tx.order_id).with_for_update())

    wallet = wallet_service.lock_wallet(db, tx.user_id)
    credits = tx.amount_usd if tx.amount_usd else pricing.to_credits(tx.amount, tx.currency, tx.fx_rate)
    paid_text = _kes_text(tx.amount) + (f", receipt {receipt}" if receipt else "")
    wallet_service.credit(db, wallet, credits, WalletEntryKind.deposit, f"DEP-{tx.reference}",
                          f"Credits bought by M-Pesa ({paid_text})", transaction_id=tx.id)
    tx.status = TransactionStatus.success
    tx.amount_paid = p.amount_minor
    tx.mpesa_receipt = receipt
    tx.gateway_response = f"Paid by M-Pesa ({paid_text})."
    tx.paid_at = utcnow()
    tx.processed_at = utcnow()

    if order is not None:
        _pay_order(db, tx, order, credits, receipt)
    else:
        notify(db, tx.user_id, "payment", "Credits added",
               f"${credits / 100:,.2f} in credits was added to your balance ({paid_text}).", "/wallet")
    return tx


def _pay_order(db: Session, tx: Transaction, order: Order, credits: int, receipt: str | None) -> None:
    """Use the credits this payment just added to pay its order. If the order can no longer be paid, the
    credits simply stay in the customer's balance."""
    from services.orders import service as order_service
    reason = None
    if order.status == OrderStatus.pending and order.payment_status == PaymentStatus.unpaid:
        try:
            with db.begin_nested():
                order_service._settle_from_wallet(db, order, None,
                                                  f"Paid by M-Pesa ({_kes_text(tx.amount)}"
                                                  + (f", receipt {receipt})." if receipt else ")."))
                order.payment_method = CHANNEL
            return
        except HTTPException as e:
            reason = str(e.detail)
            db.refresh(order)
    reason = reason or (order.status_note or order.status.value)
    notify(db, tx.user_id, "payment", "Payment received — credits added",
           f"We received {_kes_text(tx.amount)} by M-Pesa, but order {order.reference} could no longer be completed "
           f"({reason}). ${credits / 100:,.2f} in credits was added to your balance instead.", "/wallet")


def lock_tx(db: Session, tx_id: int) -> Transaction:
    return db.scalar(select(Transaction).where(Transaction.id == tx_id).with_for_update())


def refresh(db: Session, client: PalplussClient, tx: Transaction, min_interval: int | None = None) -> Transaction:
    """Ask Palpluss for the current status of a pending transaction (throttled) and apply it."""
    if tx.gateway != GATEWAY or tx.status != TransactionStatus.pending or not tx.gateway_transaction_id:
        return tx
    if not client.configured:
        return tx
    now = utcnow()
    wait = POLL_MIN_INTERVAL if min_interval is None else min_interval
    if tx.last_checked_at and (now - tx.last_checked_at).total_seconds() < wait:
        return tx
    tx = lock_tx(db, tx.id)
    if tx.status != TransactionStatus.pending:
        return tx
    tx.last_checked_at = now
    try:
        data = client.get_transaction(tx.gateway_transaction_id)
    except PalplussError as e:
        log.info("Status check for %s failed: %s", tx.reference, e.code)
        return tx
    return apply_result(db, tx, data)


def reconcile_pending(db: Session, client: PalplussClient | None = None, limit: int = 20) -> dict:
    """Cron: settle pending M-Pesa payments whose callback never arrived; close ones with no final answer."""
    client = client or get_client()
    if not client.configured:
        return {"checked": 0, "abandoned": 0}
    now = utcnow()
    rows = db.scalars(select(Transaction).where(
        Transaction.gateway == GATEWAY, Transaction.status == TransactionStatus.pending,
        Transaction.created_at < now - timedelta(seconds=60)).order_by(Transaction.created_at).limit(limit)).all()
    checked = abandoned = 0
    for tx in rows:
        if tx.gateway_transaction_id:
            tx = refresh(db, client, tx, min_interval=30)
            checked += 1
        if tx.status == TransactionStatus.pending and tx.created_at < now - GIVE_UP_AFTER:
            tx = lock_tx(db, tx.id)
            if tx.status == TransactionStatus.pending:
                tx.status = TransactionStatus.abandoned
                tx.gateway_response = "No final answer from M-Pesa. No money was taken; if it was, contact support with your M-Pesa message."
                abandoned += 1
        db.commit()
    return {"checked": checked, "abandoned": abandoned}


def find_for_callback(db: Session, provider_id: str | None, reference: str | None) -> Transaction | None:
    if provider_id:
        tx = db.scalar(select(Transaction).where(Transaction.gateway == GATEWAY,
                                                 Transaction.gateway_transaction_id == provider_id))
        if tx:
            return tx
    if reference:
        # Prompt sent but the STK response was lost (timeout): match on our accountReference; the fetched
        # transaction must then carry that same reference (checked in apply_result).
        return db.scalar(select(Transaction).where(Transaction.gateway == GATEWAY, Transaction.reference == reference,
                                                   Transaction.gateway_transaction_id.is_(None)))
    return None
