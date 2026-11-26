import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.config import settings
from core.deps import get_current_user
from database import get_db
from models.transaction import Transaction, TransactionStatus
from models.user import User
from schemas.wallet import DepositInit, DepositInitOut, PaymentConfigOut, TransactionOut
from services import paystack_service
from services.paystack_service import PaystackClient, get_client

router = APIRouter(prefix="/api/payments", tags=["Payments (Paystack)"])
log = logging.getLogger("voxline.payments")


async def _raw_body(request: Request) -> bytes:
    return await request.body()


@router.get("/config", response_model=PaymentConfigOut, summary="Whether deposits are enabled on this server")
def payment_config():
    return PaymentConfigOut(configured=settings.paystack_configured, currency=settings.CURRENCY,
                            min_deposit=settings.MIN_DEPOSIT, max_deposit=settings.MAX_DEPOSIT,
                            public_key=settings.PAYSTACK_PUBLIC_KEY or None)


@router.post("/paystack/initialize", response_model=DepositInitOut, status_code=status.HTTP_201_CREATED,
             summary="Start a wallet deposit; returns the Paystack checkout URL")
def initialize(data: DepositInit, user: User = Depends(get_current_user), db: Session = Depends(get_db),
               client: PaystackClient = Depends(get_client)):
    tx = paystack_service.initialize_deposit(db, client, user, data.amount)
    db.commit()
    return DepositInitOut(reference=tx.reference, authorization_url=tx.authorization_url, access_code=tx.access_code)


@router.get("/paystack/verify/{reference}", response_model=TransactionOut,
            summary="Verify a deposit with Paystack (server-to-server) and credit the wallet once")
def verify(reference: str, user: User = Depends(get_current_user), db: Session = Depends(get_db),
           client: PaystackClient = Depends(get_client)):
    tx = db.scalar(select(Transaction).where(Transaction.reference == reference, Transaction.user_id == user.id))
    if tx is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transaction not found")
    if tx.status == TransactionStatus.success:
        return tx
    data = client.verify(reference)
    tx = paystack_service.apply_verification(db, reference, data)
    db.commit()
    return tx


@router.post("/paystack/webhook", status_code=status.HTTP_200_OK, include_in_schema=True,
             summary="Paystack webhook receiver (signature-verified)")
def webhook(request: Request, raw: bytes = Depends(_raw_body), db: Session = Depends(get_db),
            client: PaystackClient = Depends(get_client)):
    if not paystack_service.valid_webhook_signature(raw, request.headers.get("x-paystack-signature")):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid signature")
    try:
        event = json.loads(raw)
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid JSON")

    if event.get("event") == "charge.success":
        reference = (event.get("data") or {}).get("reference")
        if reference:
            # Never trust the webhook body alone — confirm with Paystack's verify endpoint.
            data = client.verify(reference)
            paystack_service.apply_verification(db, reference, data)
            db.commit()
    return {"received": True}
