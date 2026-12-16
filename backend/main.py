import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from core.config import settings
from database import SessionLocal, engine
from middleware.security import SecurityMiddleware
from routes import (account, admin, admin_services, auth, catalog, google_auth, internal, my_numbers, my_services, number_services, numbers,
                    orders, payments, pricing, telecom, wallet)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

DESCRIPTION = """
REST API for **Voxline**, a marketplace for virtual phone numbers, proxies and RDP servers.

* Browser clients authenticate with an httpOnly session cookie (set by `/api/auth/login`) and must send
  `X-Requested-With: voxline` on state-changing requests.
* API clients can instead send `Authorization: Bearer <access_token>`.
* All money values are integers in **minor units** (e.g. 150000 = KES 1,500.00).
* Orders are generic: `POST /api/orders` with `service_type` (`number` | `proxy` | `rdp`). Proxies and RDPs
  take an `item_id`; numbers are ordered by service: `number_service`, `country`, `mode`
  (`activation` | `rental` + `rental_days`) and `delivery` (`sms` | `voice`). A free line is assigned.
* Proxy / RDP access details are encrypted at rest and only returned by the owner-only
  `/api/my-services/{proxies|rdps}/{id}/credentials` endpoints.
"""

log = logging.getLogger("voxline.housekeeping")


def _housekeeping_once() -> None:
    from services.orders.service import run_housekeeping
    db = SessionLocal()
    try:
        result = run_housekeeping(db)
        from services.palpluss_service import reconcile_pending
        result["payments"] = reconcile_pending(db)
        if any(result.values()):
            log.info("housekeeping: %s", result)
    except Exception:  # never let a bad run kill the loop
        db.rollback()
        log.exception("housekeeping failed")
    finally:
        db.close()


async def _housekeeping_loop(interval: int) -> None:
    while True:
        await asyncio.sleep(interval)
        await asyncio.to_thread(_housekeeping_once)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = None
    if settings.HOUSEKEEPING_INTERVAL_SECONDS > 0:
        task = asyncio.create_task(_housekeeping_loop(settings.HOUSEKEEPING_INTERVAL_SECONDS))
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    lifespan=lifespan,
    title="Voxline API",
    version="3.0.0",
    description=DESCRIPTION,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(SecurityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
)

for router in (auth.router, account.router, numbers.router, catalog.proxies, catalog.rdps, orders.router,
               my_services.proxies, my_services.rdps, wallet.router, payments.router, telecom.router,
               pricing.public, pricing.admin, pricing.packs_admin, admin.router, admin_services.router, number_services.public,
               number_services.admin, internal.router, google_auth.router):
    app.include_router(router)
app.include_router(my_numbers.router, prefix="/api/my-services/numbers")
app.include_router(my_numbers.router, prefix="/api/my-numbers", include_in_schema=False)  # v1 path, kept for compatibility


@app.get("/api/health", tags=["System"])
def health() -> dict:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok", "environment": settings.ENVIRONMENT, "payments_configured": settings.palpluss_configured}
