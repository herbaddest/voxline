"""Seed development data: countries + a small *seeded* inventory.

Seeded numbers are marked `is_seeded=True` and `provider="seed"`. They are NOT real telecom lines
and are never connected; remove them before launch with:  python -m scripts.seed --purge

Usage (from backend/):
    python -m scripts.seed            # idempotent insert
    python -m scripts.seed --purge    # delete unused seeded numbers
"""
import sys

from sqlalchemy import delete, select

from core.config import settings
from database import SessionLocal
from models.number import Country, NumberStatus, NumberType, PhoneNumber
from models.order import Order

COUNTRIES = [
    ("Kenya", "KE", "+254"), ("Nigeria", "NG", "+234"), ("Ghana", "GH", "+233"), ("South Africa", "ZA", "+27"),
    ("United Kingdom", "GB", "+44"), ("United States", "US", "+1"), ("Canada", "CA", "+1"), ("Germany", "DE", "+49"),
    ("Netherlands", "NL", "+31"), ("Uganda", "UG", "+256"), ("Tanzania", "TZ", "+255"), ("Rwanda", "RW", "+250"),
]

# (number, iso, type, sms, voice, price_major, period_days)
NUMBERS = [
    ("+254711204518", "KE", "mobile", True, True, 650, 30),
    ("+254722381940", "KE", "mobile", True, False, 500, 30),
    ("+254733602117", "KE", "mobile", True, True, 650, 30),
    ("+254203418820", "KE", "local", False, True, 900, 30),
    ("+2348031245560", "NG", "mobile", True, False, 700, 30),
    ("+2349064418823", "NG", "mobile", True, True, 850, 30),
    ("+233244813025", "GH", "mobile", True, False, 700, 30),
    ("+27821457736", "ZA", "mobile", True, True, 950, 30),
    ("+447700184239", "GB", "mobile", True, True, 1200, 30),
    ("+447700562018", "GB", "mobile", True, False, 1100, 30),
    ("+442038085512", "GB", "local", False, True, 1400, 30),
    ("+12025550184", "US", "local", True, True, 1000, 30),
    ("+13125550142", "US", "local", True, True, 1000, 30),
    ("+18885550123", "US", "toll_free", True, True, 1800, 30),
    ("+14165550199", "CA", "local", True, True, 1100, 30),
    ("+4915112345678", "DE", "mobile", True, False, 1300, 30),
    ("+31612345078", "NL", "mobile", True, False, 1300, 30),
    ("+256772104455", "UG", "mobile", True, False, 600, 30),
    ("+255754210983", "TZ", "mobile", True, False, 600, 30),
]


def seed() -> None:
    db = SessionLocal()
    try:
        by_iso = {}
        for name, iso, dial in COUNTRIES:
            c = db.scalar(select(Country).where(Country.iso_code == iso))
            if c is None:
                c = Country(name=name, iso_code=iso, dial_code=dial, is_active=True)
                db.add(c)
                db.flush()
            by_iso[iso] = c
        added = 0
        for num, iso, ntype, sms, voice, price, days in NUMBERS:
            if db.scalar(select(PhoneNumber.id).where(PhoneNumber.number == num)):
                continue
            db.add(PhoneNumber(
                number=num, country_id=by_iso[iso].id, number_type=NumberType(ntype), sms_capable=sms, voice_capable=voice,
                price=price * 100, currency=settings.CURRENCY, billing_period_days=days, status=NumberStatus.available,
                provider="seed", is_seeded=True, notes="Seeded development inventory — not a real line.",
            ))
            added += 1
        db.commit()
        print(f"Countries: {len(by_iso)}  |  seeded numbers added: {added}")
    finally:
        db.close()


def purge() -> None:
    db = SessionLocal()
    try:
        used = select(Order.phone_number_id)
        res = db.execute(delete(PhoneNumber).where(PhoneNumber.is_seeded.is_(True), PhoneNumber.id.notin_(used)))
        db.commit()
        print(f"Deleted {res.rowcount} unused seeded numbers (seeded numbers with orders were kept).")
    finally:
        db.close()


if __name__ == "__main__":
    purge() if "--purge" in sys.argv else seed()
