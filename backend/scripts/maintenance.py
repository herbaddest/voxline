"""Housekeeping for cron (every 1-5 minutes).

- expires unpaid reservations (30 min) and releases their lines/stock
- closes number activations whose window has ended: completed if a code arrived, otherwise failed and refunded to the wallet
- ends number rentals and proxy/RDP terms that have run out

Run it often: activation refunds wait for this job.

    */5 * * * * cd /srv/voxline/backend && .venv/bin/python -m scripts.maintenance
"""
from database import SessionLocal
from services.orders.service import run_housekeeping

if __name__ == "__main__":
    db = SessionLocal()
    try:
        print(run_housekeeping(db))
    finally:
        db.close()
