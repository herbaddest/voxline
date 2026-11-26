"""Order handler for numbers sold per service (activation or rental).

The customer chooses a service, a country, a mode and how codes are delivered. `reserve` picks a free
line in that country that has never been used for the same service, holds it for the unpaid order, and
prices the order from the service's price matrix. The line is revealed once the order is paid.
"""
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from core.config import settings
from core.time import utcnow
from models.number import NumberStatus, PhoneNumber
from models.number_service import DeliveryMethod, NumberMode
from models.order import Order, OrderStatus, ServiceType
from services.numbers import codes, offers, provisioning
from services.orders.base import OrderRequest, ReservedItem, ServiceHandler


class NumberHandler(ServiceHandler):
    service_type = ServiceType.number
    noun = "number"
    instant_activation = True   # paid → number shown immediately, the activation window starts

    def _number(self, db: Session, order: Order) -> PhoneNumber:
        return db.scalar(select(PhoneNumber).where(PhoneNumber.id == order.phone_number_id).with_for_update())

    @staticmethod
    def _parse(req: OrderRequest):
        if not req.number_service or not req.country or req.mode is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                "Numbers are ordered by service: number_service, country and mode are required")
        days = offers.validate_choice(req.mode, req.rental_days)
        return req.mode, days, req.delivery or DeliveryMethod.sms

    def price(self, db: Session, req: OrderRequest) -> tuple[int, str]:
        mode, days, _ = self._parse(req)
        service = offers.get_service(db, req.number_service)
        country = offers.get_country(db, req.country)
        return offers.price_for_choice(db, service, country, mode, days)

    def reserve(self, db: Session, user, req: OrderRequest, reserved_until) -> ReservedItem:
        mode, days, delivery = self._parse(req)
        service = offers.get_service(db, req.number_service)
        country = offers.get_country(db, req.country)
        price, currency = offers.price_for_choice(db, service, country, mode, days)

        number = db.scalar(offers.usable_numbers_query(country.id, service.id, delivery)
                           .order_by(PhoneNumber.id).limit(1).with_for_update(skip_locked=True))
        if number is None:
            how = "voice-call" if delivery == DeliveryMethod.voice else "SMS"
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"No {country.name} numbers that receive {how} codes are free for {service.name} right now.")
        number.status = NumberStatus.reserved
        number.owner_id = user.id
        number.reserved_until = reserved_until
        return ReservedItem(
            label=f"{service.name} number", detail=f"{offers.mode_label(mode, days)} · {offers.DELIVERY_LABEL[delivery]}",
            country_name=country.name, country_iso=country.iso_code, amount=price, currency=currency, period_days=days,
            order_fields={"phone_number_id": number.id, "number_service_id": service.id, "number_mode": mode,
                          "delivery_method": delivery},
        )

    def on_paid(self, db: Session, order: Order) -> None:
        self._number(db, order).reserved_until = None

    def on_processing(self, db: Session, order: Order) -> str | None:
        provisioning.begin_provisioning(self._number(db, order))
        return "Number assigned."

    def on_active(self, db: Session, order: Order) -> str | None:
        number = self._number(db, order)
        provisioning.activate(number, order.user_id, order.billing_period_days)
        now = utcnow()
        order.activated_at = now
        if order.number_mode == NumberMode.activation:
            order.activation_expires_at = now + timedelta(minutes=settings.ACTIVATION_WINDOW_MINUTES)
            number.expires_at = order.activation_expires_at
            return (f"Use the number now. It is held for {settings.ACTIVATION_WINDOW_MINUTES} minutes; "
                    "if no code arrives in that time, your credits are refunded.")
        return f"Your number is ready for {order.billing_period_days} days." if order.billing_period_days else None

    def refundable_when_active(self, db: Session, order: Order) -> bool:
        return order.number_mode == NumberMode.activation and not codes.code_received(db, order)

    def customer_cancel(self, db: Session, order: Order) -> None:
        if order.number_mode != NumberMode.activation:
            raise HTTPException(status.HTTP_409_CONFLICT, "Rentals can't be cancelled once active. Contact support.")
        if order.activation_expires_at is not None and order.activation_expires_at < utcnow():
            raise HTTPException(status.HTTP_409_CONFLICT, "The activation window has ended.")
        if codes.code_received(db, order):
            raise HTTPException(status.HTTP_409_CONFLICT, "A code has already arrived, so this activation can't be refunded.")
        number = self._number(db, order)
        if number is not None and number.owner_id == order.user_id:
            provisioning.release(number, relist=True)   # back on sale for other services only

    def on_completed(self, db: Session, order: Order) -> None:
        number = self._number(db, order)
        if number.owner_id == order.user_id:
            provisioning.release(number, relist=order.number_mode == NumberMode.activation)

    def on_cancelled(self, db: Session, order: Order, was_active: bool) -> None:
        number = self._number(db, order)
        if number is not None and number.owner_id == order.user_id:
            provisioning.release(number, relist=not was_active or order.number_mode == NumberMode.activation)

    def ended_activations(self, db: Session) -> list[tuple[Order, bool]]:
        rows = db.scalars(select(Order).options(joinedload(Order.number_service))
                          .where(Order.service_type == ServiceType.number, Order.status == OrderStatus.active,
                                 Order.number_mode == NumberMode.activation, Order.activation_expires_at < utcnow())
                          .with_for_update(of=Order, skip_locked=True)).unique().all()
        out = []
        for order in rows:
            used = codes.code_received(db, order)
            number = self._number(db, order)
            if number is not None and number.owner_id == order.user_id:
                provisioning.release(number, relist=True)  # back on sale for other services
            out.append((order, used))
        return out

    def expire_ended_terms(self, db: Session) -> list[Order]:
        numbers = db.scalars(select(PhoneNumber).where(PhoneNumber.status == NumberStatus.assigned, PhoneNumber.expires_at < utcnow())
                             .with_for_update(skip_locked=True)).all()
        ended = []
        for number in numbers:
            order = db.scalar(select(Order).where(Order.phone_number_id == number.id, Order.user_id == number.owner_id,
                                                  Order.status == OrderStatus.active).order_by(Order.id.desc()))
            if order is not None and order.number_mode == NumberMode.activation:
                continue  # closed (and possibly refunded) by ended_activations
            if order:
                ended.append(order)
            provisioning.release(number, relist=False)
        return ended

    def service_id(self, order: Order) -> int | None:
        return order.phone_number_id
