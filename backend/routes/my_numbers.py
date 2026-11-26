from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from core.deps import get_current_user
from database import get_db
from models.number import NumberStatus, PhoneNumber
from models.order import Order, OrderStatus
from models.user import User
from schemas.numbers import MyNumberOut
from services.orders import service as order_service
from services.numbers.messaging import FeatureUnavailable, list_messages, sms_availability
from services.numbers.voice import list_calls, voice_availability

router = APIRouter(tags=["My Services"])  # mounted at /api/my-services/numbers (and legacy /api/my-numbers) in main.py

OWNED_STATUSES = (NumberStatus.assigned,)


def _latest_order(db: Session, number: PhoneNumber, user: User) -> Order | None:
    return db.scalar(select(Order).where(Order.phone_number_id == number.id, Order.user_id == user.id)
                     .order_by(Order.id.desc()).limit(1))


def _out(db: Session, n: PhoneNumber, user: User) -> MyNumberOut:
    out = MyNumberOut.model_validate(n)
    o = _latest_order(db, n, user)
    if o:
        out.order_reference, out.order_status = o.reference, o.status.value
        out.paid_usd, out.paid_amount, out.paid_currency = o.price_usd, o.amount, o.currency
    return out


def _owned(db: Session, user: User, number_id: int) -> PhoneNumber:
    n = db.scalar(select(PhoneNumber).options(joinedload(PhoneNumber.country))
                  .where(PhoneNumber.id == number_id, PhoneNumber.owner_id == user.id, PhoneNumber.status.in_(OWNED_STATUSES)))
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Number not found")
    return n


@router.get("", response_model=list[MyNumberOut], summary="Numbers currently assigned to the user")
def my_numbers(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order_service.run_housekeeping(db)
    numbers = db.scalars(select(PhoneNumber).options(joinedload(PhoneNumber.country))
                         .where(PhoneNumber.owner_id == user.id, PhoneNumber.status.in_(OWNED_STATUSES))
                         .order_by(PhoneNumber.assigned_at.desc())).all()
    return [_out(db, n, user) for n in numbers]


@router.get("/{number_id}", response_model=MyNumberOut)
def my_number(number_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _out(db, _owned(db, user, number_id), user)


@router.get("/{number_id}/features", summary="Whether SMS / calls are operational for this number, and why not")
def number_features(number_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    n = _owned(db, user, number_id)
    sms_ok, sms_reason = sms_availability(n)
    voice_ok, voice_reason = voice_availability(n)
    return {"sms": {"available": sms_ok, "reason": None if sms_ok else sms_reason},
            "voice": {"available": voice_ok, "reason": None if voice_ok else voice_reason}}


@router.get("/{number_id}/messages", summary="SMS inbox (requires a connected telecom provider)")
def number_messages(number_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = _owned(db, user, number_id)
    try:
        msgs = list_messages(db, n)
    except FeatureUnavailable as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, e.reason)
    return [{"id": m.id, "sender": m.sender, "body": m.body, "received_at": m.received_at} for m in msgs]


@router.get("/{number_id}/calls", summary="Call log (requires a connected telecom provider)")
def number_calls(number_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = _owned(db, user, number_id)
    try:
        calls = list_calls(db, n)
    except FeatureUnavailable as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, e.reason)
    return [{"id": c.id, "direction": c.direction.value, "counterparty": c.counterparty, "status": c.status,
             "duration_seconds": c.duration_seconds, "started_at": c.started_at} for c in calls]
