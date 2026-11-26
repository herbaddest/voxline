"""My Services: proxies and RDP servers owned by the signed-in user.

Privacy rules
* Every query is scoped to `user_id == current user`; another user's ID returns 404 (not 403) so
  existence is not leaked.
* List/detail payloads never contain credentials. They are decrypted only by the dedicated
  `/credentials` endpoints, only for the owner, only while the service is active, and are sent with
  `Cache-Control: no-store`.
"""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from core.deps import get_current_user
from database import get_db
from models.base import ServiceStatus
from models.order import Order, OrderEvent, OrderStatus
from models.proxy import ProxyAuthMethod, ProxyOrder
from models.rdp import RDPOrder
from models.user import User
from routes.serializers import my_service_out
from schemas.products import AllowedIPsUpdate, MyProxyOut, MyRDPOut, ProxyCredentialsOut, RDPCredentialsOut
from services.credentials import decrypt
from services.orders import service as order_service
from services.proxies.provider import get_proxy_provider

proxies = APIRouter(prefix="/api/my-services/proxies", tags=["My Services"])
rdps = APIRouter(prefix="/api/my-services/rdps", tags=["My Services"])

HIDDEN = (ServiceStatus.cancelled,)


def _owned_query(model, user: User):
    """Instances the user has paid for (unpaid reservations and cancelled-before-delivery are hidden)."""
    return (select(model).join(Order, Order.id == model.order_id).options(joinedload(model.order))
            .where(model.user_id == user.id, Order.user_id == user.id,
                   Order.status != OrderStatus.pending, model.service_status.notin_(HIDDEN)))


def _owned(db: Session, model, user: User, service_id: int, lock: bool = False):
    stmt = _owned_query(model, user).where(model.id == service_id)
    if lock:
        stmt = stmt.with_for_update(of=model)
    inst = db.scalar(stmt)
    if inst is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Service not found")
    return inst


def _secret_response(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"


def _credentials(inst) -> dict:
    if inst.service_status != ServiceStatus.active:
        msg = {ServiceStatus.provisioning: "Access details are not ready yet. They appear here once the service is active.",
               ServiceStatus.suspended: "This service is suspended. Contact support to restore access."}.get(
            inst.service_status, "This service has ended; access details are no longer available.")
        raise HTTPException(status.HTTP_409_CONFLICT, msg)
    data = decrypt(inst.credentials_enc)
    if not data:
        raise HTTPException(status.HTTP_409_CONFLICT, "Access details are unavailable. Contact support.")
    return data


# ------------------------------------------------------------------ proxies
@proxies.get("", response_model=list[MyProxyOut], summary="Proxies purchased by the user")
def my_proxies(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order_service.run_housekeeping(db)
    rows = db.scalars(_owned_query(ProxyOrder, user).order_by(ProxyOrder.created_at.desc())).all()
    return [my_service_out(i) for i in rows]


@proxies.get("/{service_id}", response_model=MyProxyOut)
def my_proxy(service_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return my_service_out(_owned(db, ProxyOrder, user, service_id))


@proxies.get("/{service_id}/credentials", response_model=ProxyCredentialsOut,
             summary="Reveal proxy connection details (owner only, active services only, never cached)")
def my_proxy_credentials(service_id: int, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _secret_response(response)
    inst = _owned(db, ProxyOrder, user, service_id)
    c = _credentials(inst)
    scheme = "socks5" if inst.protocol.value == "socks5" else "http"
    auth = f"{c['username']}:{c['password']}@" if c.get("username") and c.get("password") else ""
    return ProxyCredentialsOut(host=c["host"], port=c["port"], username=c.get("username"), password=c.get("password"),
                               protocol=inst.protocol, connection_string=f"{scheme}://{auth}{c['host']}:{c['port']}")


@proxies.put("/{service_id}/allowed-ips", response_model=MyProxyOut, summary="Set the IP whitelist for an IP-authenticated proxy")
def set_allowed_ips(service_id: int, data: AllowedIPsUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    inst = _owned(db, ProxyOrder, user, service_id, lock=True)
    if inst.auth_method == ProxyAuthMethod.user_pass:
        raise HTTPException(status.HTTP_409_CONFLICT, "This proxy uses username/password authentication only")
    if inst.service_status not in (ServiceStatus.provisioning, ServiceStatus.active):
        raise HTTPException(status.HTTP_409_CONFLICT, "The whitelist can only be changed while the service is pending or active")
    inst.allowed_ips = data.allowed_ips
    provider = get_proxy_provider()
    if provider.is_automatic():
        provider.update_whitelist(inst, data.allowed_ips)
    db.add(OrderEvent(order_id=inst.order_id, status=inst.order.status, actor_id=user.id,
                      note=f"Customer updated the IP whitelist ({len(data.allowed_ips)} entr{'y' if len(data.allowed_ips) == 1 else 'ies'})."))
    db.commit()
    return my_service_out(_owned(db, ProxyOrder, user, service_id))


# ------------------------------------------------------------------ RDPs
@rdps.get("", response_model=list[MyRDPOut], summary="RDP servers purchased by the user")
def my_rdps(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order_service.run_housekeeping(db)
    rows = db.scalars(_owned_query(RDPOrder, user).order_by(RDPOrder.created_at.desc())).all()
    return [my_service_out(i) for i in rows]


@rdps.get("/{service_id}", response_model=MyRDPOut)
def my_rdp(service_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return my_service_out(_owned(db, RDPOrder, user, service_id))


@rdps.get("/{service_id}/credentials", response_model=RDPCredentialsOut,
          summary="Reveal RDP login (owner only, active services only, never cached)")
def my_rdp_credentials(service_id: int, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _secret_response(response)
    c = _credentials(_owned(db, RDPOrder, user, service_id))
    return RDPCredentialsOut(host=c["host"], port=c["port"], username=c["username"], password=c["password"])
