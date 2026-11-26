import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from core.config import settings
from database import engine
from middleware.security import SecurityMiddleware
from routes import account, admin, auth, my_numbers, numbers, orders, payments, telecom, wallet

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

DESCRIPTION = """
REST API for **Voxline**, a virtual phone number platform.

* Browser clients authenticate with an httpOnly session cookie (set by `/api/auth/login`) and must send
  `X-Requested-With: voxline` on state-changing requests.
* API clients can instead send `Authorization: Bearer <access_token>`.
* All money values are integers in **minor units** (e.g. 150000 = KES 1,500.00).
"""

app = FastAPI(
    title="Voxline API",
    version="1.0.0",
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

for r in (auth, account, numbers, orders, my_numbers, wallet, payments, telecom, admin):
    app.include_router(r.router)


@app.get("/api/health", tags=["System"])
def health() -> dict:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok", "environment": settings.ENVIRONMENT, "paystack_configured": settings.paystack_configured}
