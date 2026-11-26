import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from core.config import settings
from database import engine
from middleware.security import SecurityMiddleware
from routes import (account, admin, admin_services, auth, catalog, my_numbers, my_services, numbers, orders, payments,
                    pricing, telecom, wallet)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

DESCRIPTION = """
REST API for **Voxline**, a marketplace for virtual phone numbers, proxies and RDP servers.

* Browser clients authenticate with an httpOnly session cookie (set by `/api/auth/login`) and must send
  `X-Requested-With: voxline` on state-changing requests.
* API clients can instead send `Authorization: Bearer <access_token>`.
* All money values are integers in **minor units** (e.g. 150000 = KES 1,500.00).
* Orders are generic: `POST /api/orders` with `service_type` (`number` | `proxy` | `rdp`) and `item_id`.
* Proxy / RDP access details are encrypted at rest and only returned by the owner-only
  `/api/my-services/{proxies|rdps}/{id}/credentials` endpoints.
"""

app = FastAPI(
    title="Voxline API",
    version="2.0.0",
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
               pricing.public, pricing.admin, admin.router, admin_services.router):
    app.include_router(router)
app.include_router(my_numbers.router, prefix="/api/my-services/numbers")
app.include_router(my_numbers.router, prefix="/api/my-numbers", include_in_schema=False)  # v1 path, kept for compatibility


@app.get("/api/health", tags=["System"])
def health() -> dict:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok", "environment": settings.ENVIRONMENT, "paystack_configured": settings.paystack_configured}
