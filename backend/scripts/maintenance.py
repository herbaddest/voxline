"""Housekeeping for cron (e.g. every 5 minutes): expire unpaid reservations and ended number terms.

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
