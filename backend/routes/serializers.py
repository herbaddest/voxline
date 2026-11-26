"""Helpers that turn ORM objects into response schemas with derived fields.

Credentials are NEVER serialized here: list/detail payloads only expose whether access details
exist (`credentials_available` / `delivery_set`). The decrypted values are served exclusively by the
owner-only `/credentials` endpoints in routes/my_services.py.
"""
from sqlalchemy.orm import joinedload, selectinload

from models.order import Order, PaymentStatus, ServiceType
from schemas.orders import AdminOrderOut, OrderOut
from schemas.products import MyProxyOut, MyRDPOut, ProxyProductOut, RDPPlanOut
from services import pricing
from services.catalog_common import stock_label


def order_load_options(admin: bool = False) -> list:
    opts = [selectinload(Order.events), joinedload(Order.proxy_order), joinedload(Order.rdp_order),
            joinedload(Order.number_service), joinedload(Order.phone_number)]
    if admin:
        opts.append(joinedload(Order.user))
    return opts


def _instance(order: Order):
    if order.service_type == ServiceType.proxy:
        return order.proxy_order
    if order.service_type == ServiceType.rdp:
        return order.rdp_order
    return None


def order_out(order: Order, admin: bool = False) -> OrderOut:
    schema = AdminOrderOut if admin else OrderOut
    out = schema.model_validate(order)
    inst = _instance(order)
    if order.service_type == ServiceType.number:
        out.item_id = out.service_id = order.phone_number_id
        if order.number_service is not None:
            out.number_service_name, out.number_service_slug = order.number_service.name, order.number_service.slug
        # The line is shown only after payment (and always to administrators).
        if order.phone_number is not None and (admin or order.payment_status != PaymentStatus.unpaid):
            out.assigned_number = order.phone_number.number
    elif inst is not None:
        out.service_id = inst.id
        out.item_id = inst.proxy_product_id if order.service_type == ServiceType.proxy else inst.rdp_plan_id
    if admin:
        out.user_email = order.user.email if order.user else None
        if inst is not None:
            out.delivery_set = inst.credentials_enc is not None
            out.service_status = inst.service_status.value
            out.delivery_note = inst.delivery_note
            if order.service_type == ServiceType.proxy:
                out.allowed_ips = inst.allowed_ips
    return out


def product_out(p, schema=None, *, rate: pricing.Rate):
    schema = schema or (ProxyProductOut if hasattr(p, "protocol") else RDPPlanOut)
    out = schema.model_validate(p)
    out.stock_label = stock_label(p.stock)
    return pricing.apply_prices(out, p, rate)


def number_out(n, schema, rate: pricing.Rate):
    return pricing.apply_prices(schema.model_validate(n), n, rate)


def my_service_out(inst):
    schema = MyProxyOut if hasattr(inst, "protocol") else MyRDPOut
    out = schema.model_validate(inst)
    if inst.order:
        out.order_reference = inst.order.reference
        out.paid_usd, out.paid_amount, out.paid_currency = inst.order.price_usd, inst.order.amount, inst.order.currency
    out.credentials_available = inst.credentials_enc is not None
    return out
