from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from core.time import utcnow
from models.number import NumberStatus, PhoneNumber
from models.order import Order, OrderStatus, ServiceType
from services.numbers import provisioning
from services.orders.base import ReservedItem, ServiceHandler

TYPE_LABEL = {"mobile": "Mobile", "local": "Local", "toll_free": "Toll-free"}


class NumberHandler(ServiceHandler):
    service_type = ServiceType.number
    noun = "number"

    def _number(self, db: Session, order: Order) -> PhoneNumber:
        return db.scalar(select(PhoneNumber).where(PhoneNumber.id == order.phone_number_id).with_for_update())

    def reserve(self, db: Session, user, item_id: int, reserved_until) -> ReservedItem:
        number = db.scalar(select(PhoneNumber).options(joinedload(PhoneNumber.country))
                           .where(PhoneNumber.id == item_id).with_for_update(of=PhoneNumber))
        if number is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Number not found")
        if number.status != NumberStatus.available or not number.country.is_active:
            raise HTTPException(status.HTTP_409_CONFLICT, "This number is no longer available")
        number.status = NumberStatus.reserved
        number.owner_id = user.id
        number.reserved_until = reserved_until
        caps = " + ".join(c for c, ok in (("SMS", number.sms_capable), ("Voice", number.voice_capable)) if ok)
        detail = f"{TYPE_LABEL.get(number.number_type.value, 'Number')} number" + (f" · {caps}" if caps else "")
        return ReservedItem(label=number.number, detail=detail, country_name=number.country.name,
                            country_iso=number.country.iso_code, amount=number.price, currency=number.currency,
                            period_days=number.billing_period_days, order_fields={"phone_number_id": number.id})

    def on_paid(self, db: Session, order: Order) -> None:
        self._number(db, order).reserved_until = None

    def on_processing(self, db: Session, order: Order) -> str | None:
        return provisioning.begin_provisioning(self._number(db, order))

    def on_active(self, db: Session, order: Order) -> str | None:
        provisioning.activate(self._number(db, order), order.user_id, order.billing_period_days)
        return None

    def on_completed(self, db: Session, order: Order) -> None:
        number = self._number(db, order)
        if number.owner_id == order.user_id:
            provisioning.release(number, relist=False)

    def on_cancelled(self, db: Session, order: Order, was_active: bool) -> None:
        number = self._number(db, order)
        if number is not None and number.owner_id == order.user_id:
            provisioning.release(number, relist=not was_active)

    def expire_ended_terms(self, db: Session) -> list[Order]:
        numbers = db.scalars(select(PhoneNumber).where(PhoneNumber.status == NumberStatus.assigned, PhoneNumber.expires_at < utcnow())
                             .with_for_update(skip_locked=True)).all()
        ended = []
        for number in numbers:
            order = db.scalar(select(Order).where(Order.phone_number_id == number.id, Order.user_id == number.owner_id,
                                                  Order.status == OrderStatus.active).order_by(Order.id.desc()))
            if order:
                ended.append(order)
            provisioning.release(number, relist=False)
        return ended

    def service_id(self, order: Order) -> int | None:
        return order.phone_number_id
