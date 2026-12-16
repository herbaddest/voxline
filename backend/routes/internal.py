"""Scheduler endpoint for serverless hosts, where no background loop can run.

GET /api/internal/cron?key=<CRON_SECRET>   (or header  Authorization: Bearer <CRON_SECRET>)

Each call: applies pending migrations, runs the first-start setup (Supabase lockdown, seed on an empty
database, admin account from ADMIN_EMAIL/ADMIN_PASSWORD), then housekeeping: expires unpaid reservations,
refunds activations that got no code in time, and ends finished rentals and terms.
Call it every 1–2 minutes from a scheduler such as cron-job.org. Without CRON_SECRET the endpoint is off (404).
"""
import hmac
import logging

from fastapi import APIRouter, HTTPException, Request

from core.config import settings
from database import SessionLocal
from services.orders.service import run_housekeeping
from services.palpluss_service import reconcile_pending
from services.setup_service import run_setup

router = APIRouter(prefix="/api/internal", tags=["System"], include_in_schema=False)
log = logging.getLogger("voxline.cron")


def _authorised(request: Request) -> bool:
    secret = settings.CRON_SECRET
    if not secret:
        raise HTTPException(status_code=404, detail="Not found")
    given = request.query_params.get("key", "")
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        given = auth[7:].strip()
    return hmac.compare_digest(given.encode(), secret.encode())


@router.get("/cron")
def cron(request: Request) -> dict:
    if not _authorised(request):
        raise HTTPException(status_code=401, detail="Invalid key")
    setup = run_setup(migrate=True)
    db = SessionLocal()
    try:
        housekeeping = run_housekeeping(db)
        try:
            payments = reconcile_pending(db)   # M-Pesa payments whose callback never arrived
        except Exception:
            db.rollback()
            log.exception("cron: payment reconciliation failed")
            payments = {"error": True}
    finally:
        db.close()
    log.info("cron: setup=%s housekeeping=%s payments=%s", setup, housekeeping, payments)
    return {"setup": setup, "housekeeping": housekeeping, "payments": payments}
