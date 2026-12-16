from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from core.config import settings
from core.deps import require_admin
from core.security import generate_reference
from database import get_db
from models.number import ConnectionStatus, Country, NumberStatus, PhoneNumber
from models.base import ProductStatus, ServiceStatus
from models.order import Order, OrderStatus, PaymentStatus, ServiceType
from models.proxy import ProxyOrder, ProxyProduct
from models.rdp import RDPOrder, RDPPlan
from models.transaction import Transaction, TransactionStatus
from models.user import User, UserRole
from models.wallet import Wallet, WalletEntryKind, WalletEntryType
from routes.serializers import order_load_options, order_out
from schemas.admin import AdminStats, AdminUserOut, AdminUserUpdate
from schemas.common import Message, Page
from schemas.numbers import AdminNumberOut, CountryIn, CountryOut, CountryUpdate, NumberCreate, NumberUpdate
from schemas.orders import AdminOrderOut, OrderStatusUpdate
from schemas.wallet import AdminTransactionOut, WalletAdjustment, WalletOut
from services import palpluss_service, wallet_service
from services.numbers import inventory as inventory_service
from services import pricing
from services.orders import service as order_service
from services.proxies.provider import get_proxy_provider
from services.rdps.provider import get_rdp_provider
from services.notification_service import notify
from services.numbers.providers.registry import get_provider

router = APIRouter(prefix="/api/admin", tags=["Admin"], dependencies=[Depends(require_admin)])


def _page(db: Session, stmt, page: int, page_size: int, order_by):
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    items = db.scalars(stmt.order_by(*order_by).offset((page - 1) * page_size).limit(page_size)).unique().all()
    return items, total


# ------------------------------------------------------------------ overview
@router.get("/stats", response_model=AdminStats)
def stats(db: Session = Depends(get_db)):
    count = lambda stmt: db.scalar(stmt) or 0  # noqa: E731
    return AdminStats(
        users=count(select(func.count(User.id))),
        numbers_total=count(select(func.count(PhoneNumber.id)).where(PhoneNumber.status != NumberStatus.retired)),
        numbers_available=count(select(func.count(PhoneNumber.id)).where(PhoneNumber.status == NumberStatus.available)),
        numbers_assigned=count(select(func.count(PhoneNumber.id)).where(PhoneNumber.status == NumberStatus.assigned)),
        orders_open=count(select(func.count(Order.id)).where(Order.status.notin_(order_service.TERMINAL))),
        orders_total=count(select(func.count(Order.id))),
        # USD value of paid orders (every order stores its USD price, including those placed before credits)
        revenue_paid=count(select(func.coalesce(func.sum(Order.price_usd), 0)).where(Order.payment_status == PaymentStatus.paid)),
        deposits_success=count(select(func.coalesce(func.sum(Transaction.amount), 0)).where(Transaction.status == TransactionStatus.success)),
        credits_sold=count(select(func.coalesce(func.sum(Transaction.amount_usd), 0)).where(Transaction.status == TransactionStatus.success)),
        credits_outstanding=count(select(func.coalesce(func.sum(Wallet.balance), 0)).where(Wallet.currency == "USD")),
        currency=settings.CURRENCY,
        payments_configured=settings.palpluss_configured,
        telecom_provider=get_provider().name,
        proxy_products_active=count(select(func.count(ProxyProduct.id)).where(ProxyProduct.status == ProductStatus.active)),
        rdp_plans_active=count(select(func.count(RDPPlan.id)).where(RDPPlan.status == ProductStatus.active)),
        proxies_active=count(select(func.count(ProxyOrder.id)).where(ProxyOrder.service_status == ServiceStatus.active)),
        rdps_active=count(select(func.count(RDPOrder.id)).where(RDPOrder.service_status == ServiceStatus.active)),
        deliveries_pending=count(select(func.count(Order.id)).where(
            Order.service_type.in_((ServiceType.proxy, ServiceType.rdp)),
            Order.status.in_((OrderStatus.payment_confirmed, OrderStatus.processing)))),
        proxy_provider=get_proxy_provider().name,
        rdp_provider=get_rdp_provider().name,
    )


@router.post("/maintenance/run", summary="Expire stale reservations and ended service terms (also run by cron script)")
def run_maintenance(db: Session = Depends(get_db)) -> dict:
    return order_service.run_housekeeping(db)


# ------------------------------------------------------------------ countries
@router.get("/countries", response_model=list[CountryOut])
def admin_countries(db: Session = Depends(get_db)):
    rows = inventory_service.countries_with_counts(db, only_active=False)
    return [CountryOut(id=c.id, name=c.name, iso_code=c.iso_code, dial_code=c.dial_code, is_active=c.is_active, available_count=n)
            for c, n in rows]


@router.post("/countries", response_model=CountryOut, status_code=status.HTTP_201_CREATED)
def create_country(data: CountryIn, db: Session = Depends(get_db)):
    if db.scalar(select(Country.id).where(Country.iso_code == data.iso_code)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Country with this ISO code already exists")
    c = Country(**data.model_dump())
    db.add(c)
    db.commit()
    return CountryOut(id=c.id, name=c.name, iso_code=c.iso_code, dial_code=c.dial_code, is_active=c.is_active)


@router.patch("/countries/{country_id}", response_model=CountryOut)
def update_country(country_id: int, data: CountryUpdate, db: Session = Depends(get_db)):
    c = db.get(Country, country_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Country not found")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    db.commit()
    return CountryOut(id=c.id, name=c.name, iso_code=c.iso_code, dial_code=c.dial_code, is_active=c.is_active)


@router.delete("/countries/{country_id}", response_model=Message)
def delete_country(country_id: int, db: Session = Depends(get_db)):
    c = db.get(Country, country_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Country not found")
    in_use = any(db.scalar(select(func.count(m.id)).where(m.country_id == c.id)) for m in (PhoneNumber, ProxyProduct, RDPPlan))
    if in_use:
        raise HTTPException(status.HTTP_409_CONFLICT, "Country has numbers, proxies or RDP plans. Deactivate it instead.")
    db.delete(c)
    db.commit()
    return Message(detail="Country deleted")


# ------------------------------------------------------------------ numbers
def _number_out(n: PhoneNumber, rate: pricing.Rate) -> AdminNumberOut:
    out = AdminNumberOut.model_validate(n)
    if n.price is not None and n.currency:
        pricing.apply_prices(out, n, rate)
    out.owner_email = n.owner.email if n.owner else None
    return out


def _get_number(db: Session, number_id: int, lock: bool = False) -> PhoneNumber:
    stmt = select(PhoneNumber).options(joinedload(PhoneNumber.country), joinedload(PhoneNumber.owner)).where(PhoneNumber.id == number_id)
    if lock:
        stmt = stmt.with_for_update(of=PhoneNumber)
    n = db.scalar(stmt)
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Number not found")
    return n


@router.get("/numbers", response_model=Page[AdminNumberOut])
def admin_numbers(
    q: str | None = Query(None, max_length=60),
    country_id: int | None = None,
    status_filter: NumberStatus | None = Query(None, alias="status"),
    seeded: bool | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(PhoneNumber).options(joinedload(PhoneNumber.country), joinedload(PhoneNumber.owner))
    if q:
        digits = "".join(c for c in q if c.isdigit())
        stmt = stmt.where(PhoneNumber.number.like(f"%{digits or q}%"))
    if country_id:
        stmt = stmt.where(PhoneNumber.country_id == country_id)
    if status_filter:
        stmt = stmt.where(PhoneNumber.status == status_filter)
    if seeded is not None:
        stmt = stmt.where(PhoneNumber.is_seeded.is_(seeded))
    items, total = _page(db, stmt, page, page_size, (PhoneNumber.created_at.desc(), PhoneNumber.id.desc()))
    rate = pricing.current_rate(db)
    return Page(items=[_number_out(n, rate) for n in items], total=total, page=page, page_size=page_size)


@router.post("/numbers", response_model=AdminNumberOut, status_code=status.HTTP_201_CREATED)
def create_number(data: NumberCreate, db: Session = Depends(get_db)):
    country = db.get(Country, data.country_id)
    if country is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown country")
    if not data.number.startswith(country.dial_code):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Number must start with {country.dial_code} for {country.name}")
    if data.status not in (NumberStatus.available, NumberStatus.inactive):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "New numbers can only be 'available' or 'inactive'")
    n = PhoneNumber(**data.model_dump(), connection_status=ConnectionStatus.not_connected)
    db.add(n)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This number already exists in inventory")
    return _number_out(_get_number(db, n.id), pricing.current_rate(db))


@router.get("/numbers/{number_id}", response_model=AdminNumberOut)
def admin_get_number(number_id: int, db: Session = Depends(get_db)):
    return _number_out(_get_number(db, number_id), pricing.current_rate(db))


@router.patch("/numbers/{number_id}", response_model=AdminNumberOut)
def update_number(number_id: int, data: NumberUpdate, db: Session = Depends(get_db)):
    n = _get_number(db, number_id, lock=True)
    changes = data.model_dump(exclude_unset=True)

    if "status" in changes and changes["status"] != n.status:
        new = changes["status"]
        if new in (NumberStatus.reserved, NumberStatus.assigned):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Reserved/assigned states are set by orders, not manually")
        if n.status in (NumberStatus.reserved, NumberStatus.assigned):
            raise HTTPException(status.HTTP_409_CONFLICT, "Number is held by an order. Update the order instead.")
    if "connection_status" in changes and n.status != NumberStatus.assigned and changes["connection_status"] != ConnectionStatus.not_connected:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only numbers assigned to a customer can be marked as connected")
    if "country_id" in changes:
        country = db.get(Country, changes["country_id"])
        if country is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown country")
        if not n.number.startswith(country.dial_code):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Number does not match {country.name} ({country.dial_code})")
    for k, v in changes.items():
        setattr(n, k, v)
    db.commit()
    return _number_out(_get_number(db, number_id), pricing.current_rate(db))


@router.delete("/numbers/{number_id}", response_model=Message)
def delete_number(number_id: int, db: Session = Depends(get_db)):
    n = _get_number(db, number_id, lock=True)
    if n.status in (NumberStatus.reserved, NumberStatus.assigned):
        raise HTTPException(status.HTTP_409_CONFLICT, "Number is held by an order and cannot be removed")
    if db.scalar(select(func.count(Order.id)).where(Order.phone_number_id == n.id)):
        n.status = NumberStatus.retired
        db.commit()
        return Message(detail="Number has order history, so it was retired instead of deleted")
    db.delete(n)
    db.commit()
    return Message(detail="Number deleted")


# ------------------------------------------------------------------ orders
@router.get("/orders", response_model=Page[AdminOrderOut])
def admin_orders(
    q: str | None = Query(None, max_length=60),
    status_filter: OrderStatus | None = Query(None, alias="status"),
    service_type: ServiceType | None = None,
    awaiting_delivery: bool = Query(False, description="Paid proxy/RDP orders not yet active"),
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(Order).join(User, User.id == Order.user_id).options(*order_load_options(admin=True))
    if q:
        term = f"%{q.strip()}%"
        stmt = stmt.where(or_(Order.reference.ilike(term), Order.item_label.ilike(term), User.email.ilike(term)))
    if status_filter:
        stmt = stmt.where(Order.status == status_filter)
    if service_type:
        stmt = stmt.where(Order.service_type == service_type)
    if awaiting_delivery:
        stmt = stmt.where(Order.service_type.in_((ServiceType.proxy, ServiceType.rdp)),
                          Order.status.in_((OrderStatus.payment_confirmed, OrderStatus.processing)))
    items, total = _page(db, stmt, page, page_size, (Order.created_at.desc(),))
    return Page(items=[order_out(o, admin=True) for o in items], total=total, page=page, page_size=page_size)


@router.get("/orders/{order_id}/transitions", summary="Statuses this order can be moved to")
def order_transitions(order_id: int, db: Session = Depends(get_db)) -> list[str]:
    o = db.get(Order, order_id)
    if o is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    return sorted(s.value for s in order_service.ADMIN_TRANSITIONS.get(o.status, set()))


@router.patch("/orders/{order_id}/status", response_model=AdminOrderOut)
def update_order_status(order_id: int, data: OrderStatusUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    order_service.admin_set_status(db, order_id, data.status, data.note, admin)
    db.commit()
    o = db.scalar(select(Order).options(*order_load_options(admin=True)).where(Order.id == order_id)
                  .execution_options(populate_existing=True))
    return order_out(o, admin=True)


# ------------------------------------------------------------------ transactions
@router.get("/transactions", response_model=Page[AdminTransactionOut])
def admin_transactions(
    q: str | None = Query(None, max_length=60),
    status_filter: TransactionStatus | None = Query(None, alias="status"),
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(Transaction).join(User, User.id == Transaction.user_id).options(joinedload(Transaction.user))
    if q:
        term = f"%{q.strip()}%"
        stmt = stmt.where(or_(Transaction.reference.ilike(term), User.email.ilike(term), Transaction.phone.ilike(term),
                              Transaction.mpesa_receipt.ilike(term), Transaction.gateway_transaction_id.ilike(term)))
    if status_filter:
        stmt = stmt.where(Transaction.status == status_filter)
    items, total = _page(db, stmt, page, page_size, (Transaction.created_at.desc(),))
    out = []
    for t in items:
        o = AdminTransactionOut.model_validate(t)
        o.user_email = t.user.email
        o.user_name = t.user.full_name
        out.append(o)
    return Page(items=out, total=total, page=page, page_size=page_size)


@router.post("/transactions/{tx_id}/check", response_model=AdminTransactionOut,
             summary="Ask Palpluss for the current status of a pending M-Pesa payment and apply it")
def admin_check_transaction(tx_id: int, db: Session = Depends(get_db),
                            client: palpluss_service.PalplussClient = Depends(palpluss_service.get_client)):
    tx = db.get(Transaction, tx_id)
    if tx is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transaction not found")
    if tx.gateway != palpluss_service.GATEWAY:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only M-Pesa (Palpluss) payments can be checked")
    tx = palpluss_service.refresh(db, client, tx, min_interval=3)
    db.commit()
    db.refresh(tx)
    o = AdminTransactionOut.model_validate(tx)
    o.user_email, o.user_name = tx.user.email, tx.user.full_name
    return o


# ------------------------------------------------------------------ users
def _user_out(db: Session, u: User) -> AdminUserOut:
    out = AdminUserOut.model_validate(u)
    out.wallet_balance = db.scalar(select(Wallet.balance).where(Wallet.user_id == u.id)) or 0
    out.numbers_count = db.scalar(select(func.count(PhoneNumber.id)).where(PhoneNumber.owner_id == u.id, PhoneNumber.status == NumberStatus.assigned)) or 0
    out.proxies_count = db.scalar(select(func.count(ProxyOrder.id)).where(ProxyOrder.user_id == u.id, ProxyOrder.service_status == ServiceStatus.active)) or 0
    out.rdps_count = db.scalar(select(func.count(RDPOrder.id)).where(RDPOrder.user_id == u.id, RDPOrder.service_status == ServiceStatus.active)) or 0
    out.orders_count = db.scalar(select(func.count(Order.id)).where(Order.user_id == u.id)) or 0
    return out


@router.get("/users", response_model=Page[AdminUserOut])
def admin_users(q: str | None = Query(None, max_length=120), role: UserRole | None = None,
                page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    stmt = select(User)
    if q:
        term = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.email.ilike(term), User.full_name.ilike(term)))
    if role:
        stmt = stmt.where(User.role == role)
    items, total = _page(db, stmt, page, page_size, (User.created_at.desc(),))
    return Page(items=[_user_out(db, u) for u in items], total=total, page=page, page_size=page_size)


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def admin_update_user(user_id: int, data: AdminUserUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if u.id == admin.id and (data.role == UserRole.user or data.is_active is False):
        raise HTTPException(status.HTTP_409_CONFLICT, "You cannot demote or suspend your own account")
    if data.role is not None:
        u.role = data.role
    if data.is_active is not None and data.is_active != u.is_active:
        u.is_active = data.is_active
        if not data.is_active:
            u.token_version += 1  # end their sessions immediately
    db.commit()
    return _user_out(db, u)


@router.post("/users/{user_id}/wallet-adjustment", response_model=WalletOut,
             summary="Manual ledger adjustment (e.g. goodwill credit or correction). Fully audited.")
def wallet_adjustment(user_id: int, data: WalletAdjustment, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.get(User, user_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    wallet = wallet_service.lock_wallet(db, user_id)
    ref = generate_reference("ADJ", 12)
    desc = f"Adjustment: {data.description}"
    try:
        if data.entry_type == WalletEntryType.credit:
            wallet_service.credit(db, wallet, data.amount, WalletEntryKind.adjustment, ref, desc, actor_id=admin.id)
        else:
            wallet_service.debit(db, wallet, data.amount, WalletEntryKind.adjustment, ref, desc, actor_id=admin.id)
    except wallet_service.InsufficientFunds:
        raise HTTPException(status.HTTP_409_CONFLICT, "Debit exceeds the credit balance")
    sign = "+" if data.entry_type == WalletEntryType.credit else "-"
    notify(db, user_id, "payment", "Credits adjusted", f"{desc} ({sign}${data.amount / 100:,.2f} in credits).", "/wallet")
    db.commit()
    return wallet
