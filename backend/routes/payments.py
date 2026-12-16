"""M-Pesa payments through Palpluss.

Customer endpoints start an STK Push (credit pack or one order) and poll its status. The callback endpoint
receives Palpluss results. Credits are only ever added by services/palpluss_service.apply_result, after the
transaction was fetched from the Palpluss API and matched reference, currency, amount and status.
"""
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.config import settings
from core.time import utcnow
from core.deps import get_current_user
from database import get_db
from models.transaction import Transaction
from models.user import User
from schemas.wallet import MpesaOrderIn, MpesaTopupIn, PaymentConfigOut, TransactionOut
from services import palpluss_service
from services.palpluss_service import PalplussClient, PalplussError, get_client

router = APIRouter(prefix="/api/payments", tags=["Payments (M-Pesa via Palpluss)"])
log = logging.getLogger("voxline.payments")

WEBHOOK_PATH = "/api/payments/palpluss/webhook"


async def _raw_body(request: Request) -> bytes:
    return await request.body()


@router.get("/config", response_model=PaymentConfigOut, summary="Whether M-Pesa payments are enabled on this server")
def payment_config():
    return PaymentConfigOut(configured=settings.palpluss_configured, currency=settings.CURRENCY.upper(),
                            max_amount=settings.PALPLUSS_MAX_STK_KES * 100)


def _started(db: Session, start) -> Transaction:
    """Run `start()`; commit the transaction row whether or not Palpluss accepted the request."""
    try:
        tx = start()
    except PalplussError:
        db.commit()   # keep the failed / uncertain attempt in the history
        raise
    db.commit()
    db.refresh(tx)
    return tx


@router.post("/palpluss/stk/topup", response_model=TransactionOut, status_code=status.HTTP_201_CREATED,
             summary="Buy a credit pack: sends an M-Pesa prompt for the exact KES amount shown")
def stk_topup(data: MpesaTopupIn, user: User = Depends(get_current_user), db: Session = Depends(get_db),
              client: PalplussClient = Depends(get_client)):
    return _started(db, lambda: palpluss_service.start_topup(db, client, user, data.pack_id, data.phone))


@router.post("/palpluss/stk/order", response_model=TransactionOut, status_code=status.HTTP_201_CREATED,
             summary="Pay one reserved order: sends an M-Pesa prompt for its exact KES amount")
def stk_order(data: MpesaOrderIn, user: User = Depends(get_current_user), db: Session = Depends(get_db),
              client: PalplussClient = Depends(get_client)):
    return _started(db, lambda: palpluss_service.start_order_payment(db, client, user, data.order_reference, data.phone))


@router.get("/palpluss/transactions/{reference}", response_model=TransactionOut,
            summary="Status of one of my M-Pesa payments (checks with Palpluss while pending)")
def payment_status(reference: str, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                   client: PalplussClient = Depends(get_client)):
    tx = db.scalar(select(Transaction).where(Transaction.reference == reference, Transaction.user_id == user.id))
    if tx is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Payment not found")
    tx = palpluss_service.refresh(db, client, tx)
    db.commit()
    db.refresh(tx)
    return tx


@router.post("/palpluss/webhook", status_code=status.HTTP_200_OK,
             summary="Palpluss callback receiver (signature-checked when PALPLUSS_WEBHOOK_SECRET is set)")
def webhook(request: Request, raw: bytes = Depends(_raw_body), db: Session = Depends(get_db),
            client: PalplussClient = Depends(get_client)):
    secret = settings.PALPLUSS_WEBHOOK_SECRET.strip()
    signed = False
    if secret:
        if not palpluss_service.verify_signature(raw, request.headers, secret):
            log.warning("Rejected Palpluss callback with a missing/invalid signature (webhook-id %s)",
                        request.headers.get("webhook-id"))
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid signature")
        signed = True
    try:
        event = json.loads(raw)
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid JSON")
    if not isinstance(event, dict):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid payload")

    event_type = event.get("event_type") or event.get("event")
    if event_type == "webhook.test":
        return {"received": True, "test": True}
    body_tx = event.get("transaction") if isinstance(event.get("transaction"), dict) else {}
    provider_id = body_tx.get("id") or body_tx.get("transaction_id")
    reference = body_tx.get("external_reference") or body_tx.get("accountReference")

    tx = palpluss_service.find_for_callback(db, provider_id and str(provider_id), reference and str(reference))
    if tx is None:
        log.info("Palpluss callback for unknown transaction %s / %s — ignored", provider_id, reference)
        return {"received": True}
    if tx.processed_at is not None or (tx.status.value != "pending" and tx.provider_status in palpluss_service.TERMINAL_STATUS):
        return {"received": True}   # duplicate delivery of something already settled

    # Never act on the callback body itself: fetch the transaction from the API. Unsigned callbacks are
    # throttled per transaction so a forged flood can't use up the API rate limit.
    min_interval = 0 if signed else 3
    tx = palpluss_service.lock_tx(db, tx.id)
    if not signed and tx.last_checked_at and (utcnow() - tx.last_checked_at).total_seconds() < min_interval:
        db.commit()
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Checked moments ago, retry later")
    tx.last_checked_at = utcnow()
    try:
        data = client.get_transaction(str(tx.gateway_transaction_id or provider_id))
    except PalplussError as e:
        db.commit()
        log.warning("Callback for %s: status check failed (%s) — asking Palpluss to retry", tx.reference, e.code)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Status check failed, retry later")
    receipt_hint = body_tx.get("mpesa_receipt") if signed else None
    palpluss_service.apply_result(db, tx, data, receipt_hint=receipt_hint and str(receipt_hint))
    still_open = tx.status.value == "pending"
    db.commit()
    if still_open and str(event_type or "").startswith("transaction."):
        # The callback says it's final but the API doesn't yet: a non-2xx answer makes Palpluss retry
        # (10 s, 30 s, 1 min, 2 min). Customer polls and the cron job check as well.
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Not final yet, retry later")
    return {"received": True}
