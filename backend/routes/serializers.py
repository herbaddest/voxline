"""Helpers that turn ORM objects into response schemas with derived fields."""
from models.order import Order
from schemas.orders import AdminOrderOut, OrderOut


def order_out(order: Order, admin: bool = False) -> OrderOut:
    schema = AdminOrderOut if admin else OrderOut
    out = schema.model_validate(order)
    pn = order.phone_number
    if pn is not None and pn.country is not None:
        out.country_iso = pn.country.iso_code
    if admin and order.user is not None:
        out.user_email = order.user.email
    return out
