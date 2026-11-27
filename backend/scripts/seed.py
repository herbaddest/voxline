"""Seed development data: countries + a small *seeded* catalogue for every category.

* Seeded numbers are marked `is_seeded=True` and `provider="seed"`. They are NOT real telecom lines
  and are never connected.
* Number services (WhatsApp, Telegram, … and General use) with a default price per service and higher
  prices in a few countries are marked `is_seeded=True`.
* Seeded proxy products and RDP plans are marked `is_seeded=True`. They are example listings with
  manual fulfilment; no upstream stock or servers exist behind them.

Remove all unused seeded rows before launch with:  python -m scripts.seed --purge

Usage (from backend/):
    python -m scripts.seed            # idempotent insert
    python -m scripts.seed --purge    # delete unused seeded numbers, proxy products and RDP plans
"""
import sys

from decimal import Decimal

from sqlalchemy import delete, select

from core.config import settings
from database import SessionLocal
from models.number import Country, NumberStatus, NumberType, PhoneNumber
from models.order import Order
from models.number_service import NumberService, NumberServicePrice
from models.proxy import ProxyAuthMethod, ProxyIPType, ProxyIPVersion, ProxyOrder, ProxyProduct, ProxyProtocol, ProxyRotation
from models.rdp import OSFamily, RDPOrder, RDPPlan

COUNTRIES = [
    ("Kenya", "KE", "+254"), ("Nigeria", "NG", "+234"), ("Ghana", "GH", "+233"), ("South Africa", "ZA", "+27"),
    ("United Kingdom", "GB", "+44"), ("United States", "US", "+1"), ("Canada", "CA", "+1"), ("Germany", "DE", "+49"),
    ("Netherlands", "NL", "+31"), ("Uganda", "UG", "+256"), ("Tanzania", "TZ", "+255"), ("Rwanda", "RW", "+250"),
]

# (number, iso, type, sms, voice). Each line can serve every service once.
NUMBERS = [
    ("+254711204518", "KE", "mobile", True, True),
    ("+254722381940", "KE", "mobile", True, False),
    ("+254733602117", "KE", "mobile", True, True),
    ("+254203418820", "KE", "local", False, True),
    ("+2348031245560", "NG", "mobile", True, False),
    ("+2349064418823", "NG", "mobile", True, True),
    ("+233244813025", "GH", "mobile", True, False),
    ("+27821457736", "ZA", "mobile", True, True),
    ("+447700184239", "GB", "mobile", True, True),
    ("+447700562018", "GB", "mobile", True, False),
    ("+442038085512", "GB", "local", False, True),
    ("+12025550184", "US", "local", True, True),
    ("+13125550142", "US", "local", True, True),
    ("+18885550123", "US", "toll_free", True, True),
    ("+14165550199", "CA", "local", True, True),
    ("+4915112345678", "DE", "mobile", True, False),
    ("+31612345078", "NL", "mobile", True, False),
    ("+256772104455", "UG", "mobile", True, False),
    ("+255754210983", "TZ", "mobile", True, False),
    ("+254745118302", "KE", "mobile", True, True),
    ("+254757220914", "KE", "mobile", True, False),
    ("+2348129904417", "NG", "mobile", True, True),
    ("+447700930441", "GB", "mobile", True, True),
    ("+12135550177", "US", "local", True, True),
]

SEED_NOTE = "Seeded development listing: fulfilled manually, no upstream stock behind it."

# Number services. Prices are USD minor units: (activation, 7-day rental, 30-day rental).
# General use ≥ $10, other services ≥ $5 (MIN_GENERAL_NUMBER_USD / MIN_SERVICE_NUMBER_USD).
# (slug, name, is_general, keywords, description, default prices, prices in PREMIUM countries)
PREMIUM = ("US", "GB", "CA", "DE", "NL")
SERVICES = [
    ("general", "General use", True, None, "Receives codes and messages from any sender.", (1000, 1800, 4500), (1250, 2200, 5500)),
    ("whatsapp", "WhatsApp", False, "whatsapp", None, (500, 950, 2400), (650, 1200, 3000)),
    ("telegram", "Telegram", False, "telegram", None, (550, 1000, 2600), (700, 1300, 3200)),
    ("facebook", "Facebook", False, "facebook,fb-", None, (500, 850, 2100), (600, 1050, 2600)),
    ("instagram", "Instagram", False, "instagram", None, (500, 850, 2100), (600, 1050, 2600)),
    ("tiktok", "TikTok", False, "tiktok", None, (500, 800, 1900), (600, 1000, 2400)),
    ("google", "Google", False, "google", "Gmail, YouTube and other Google accounts.", (500, 900, 2200), (650, 1100, 2800)),
    ("x", "X (Twitter)", False, "twitter,x.com", None, (500, 800, 1900), (600, 1000, 2400)),
]
# Countries where a service is not sold (demonstrates an inactive country override).
NOT_SOLD = {("whatsapp", "RW")}

# Proxies and RDP plans are priced in USD (KES is derived at the current rate).
# Every proxy starts at $8 (MIN_PROXY_USD), IPv4 and IPv6 alike. IPv6 only works on sites that support
# IPv6 (roughly half; not Google search or YouTube), which the catalogue says on every IPv6 product.
# Names carry no city: the country is shown as a tag next to the name. USA listings keep "USA" in the name.
# (name, iso, city, protocol, ip_type, ip_version, auth, rotation, bandwidth_gb, days, price_usd, stock)
PROXIES = [
    ("Datacenter HTTP", "KE", None, "http", "datacenter", "ipv4", "user_pass", "static", None, 30, "8.00", 25),
    ("Datacenter SOCKS5", "KE", None, "socks5", "datacenter", "ipv4", "both", "static", None, 30, "8.50", 15),
    ("Residential Rotating", "KE", None, "https", "residential", "ipv4", "user_pass", "rotating", 5, 30, "13.90", 10),
    ("ISP Static", "NG", None, "http", "isp", "ipv4", "both", "static", 50, 30, "11.50", 8),
    ("Datacenter HTTPS", "ZA", None, "https", "datacenter", "ipv4", "user_pass", "static", None, 30, "8.40", 20),
    ("Datacenter HTTPS", "GB", None, "https", "datacenter", "ipv4", "user_pass", "static", None, 30, "8.90", 30),
    ("Residential Rotating", "GB", None, "socks5", "residential", "ipv4", "user_pass", "rotating", 10, 30, "24.60", 6),
    ("USA ISP Static", "US", None, "http", "isp", "ipv4", "both", "static", 100, 30, "14.60", 12),
    ("USA Mobile 4G", "US", None, "socks5", "mobile", "ipv4", "user_pass", "rotating", 5, 7, "19.25", 3),
    ("Datacenter SOCKS5", "DE", None, "socks5", "datacenter", "ipv4", "ip_whitelist", "static", None, 30, "8.60", 20),
    ("Datacenter HTTP", "NL", None, "http", "datacenter", "ipv4", "user_pass", "static", None, 90, "22.50", None),
    ("IPv6 Datacenter", "DE", None, "socks5", "datacenter", "ipv6", "user_pass", "static", None, 30, "8.00", 200),
    ("IPv6 Datacenter", "NL", None, "http", "datacenter", "ipv6", "user_pass", "static", None, 30, "8.00", 200),
    ("IPv6 Datacenter", "GB", None, "https", "datacenter", "ipv6", "user_pass", "static", None, 30, "8.00", 150),
    ("USA IPv6 Datacenter", "US", None, "http", "datacenter", "ipv6", "both", "static", None, 30, "8.00", 150),
]
# Names used by earlier versions of this seed, so existing seeded rows are renamed instead of duplicated.
LEGACY_PROXY_NAMES = {
    ("Datacenter HTTP", "KE"): "Nairobi Datacenter HTTP",
    ("Datacenter SOCKS5", "KE"): "Nairobi Datacenter SOCKS5",
    ("Residential Rotating", "KE"): "Kenya Residential Rotating",
    ("ISP Static", "NG"): "Lagos ISP Static",
    ("Datacenter HTTPS", "ZA"): "Johannesburg Datacenter",
    ("Datacenter HTTPS", "GB"): "London Datacenter HTTPS",
    ("Residential Rotating", "GB"): "UK Residential Rotating",
    ("USA ISP Static", "US"): "New York ISP Static",
    ("USA Mobile 4G", "US"): "US Mobile 4G",
    ("Datacenter SOCKS5", "DE"): "Frankfurt Datacenter SOCKS5",
    ("Datacenter HTTP", "NL"): "Amsterdam Datacenter HTTP",
    ("IPv6 Datacenter", "DE"): "Frankfurt IPv6 Datacenter",
    ("IPv6 Datacenter", "NL"): "Amsterdam IPv6 Datacenter",
    ("IPv6 Datacenter", "GB"): "London IPv6 Datacenter",
    ("USA IPv6 Datacenter", "US"): "New York IPv6 Datacenter",
}

# (name, iso, location, os_family, os_name, cpu, ram, storage, storage_type, bandwidth_gb, admin, days, price_usd, stock)
RDPS = [
    ("Starter Windows", "KE", "Nairobi", "windows", "Windows Server 2022", 2, 4, 60, "SSD", 1000, True, 30, "19.25", 5),
    ("Business Windows", "KE", "Nairobi", "windows", "Windows Server 2022", 4, 8, 120, "NVMe", 2000, True, 30, "36.90", 3),
    ("Johannesburg Linux Desktop", "ZA", "Johannesburg", "linux", "Ubuntu 24.04 + XFCE", 2, 4, 80, "SSD", None, True, 30, "16.90", 6),
    ("London Windows Standard", "GB", "London", "windows", "Windows Server 2022", 2, 4, 80, "NVMe", None, True, 30, "24.60", 10),
    ("London Windows Pro", "GB", "London", "windows", "Windows Server 2022", 8, 16, 250, "NVMe", None, True, 30, "65.40", 4),
    ("Virginia Windows", "US", "Ashburn, VA", "windows", "Windows Server 2019", 4, 8, 160, "SSD", None, True, 30, "32.30", 8),
    ("Frankfurt Linux Workstation", "DE", "Frankfurt", "linux", "Debian 12 + GNOME", 4, 8, 160, "NVMe", None, True, 30, "30.00", 5),
    ("Amsterdam Windows Quarterly", "NL", "Amsterdam", "windows", "Windows Server 2022", 2, 4, 80, "SSD", None, True, 90, "68.50", None),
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
        for num, iso, ntype, sms, voice in NUMBERS:
            if db.scalar(select(PhoneNumber.id).where(PhoneNumber.number == num)):
                continue
            # Lines carry no price: numbers are priced per service (number_service_prices).
            db.add(PhoneNumber(
                number=num, country_id=by_iso[iso].id, number_type=NumberType(ntype), sms_capable=sms, voice_capable=voice,
                status=NumberStatus.available, provider="seed", is_seeded=True,
                notes="Seeded development inventory — not a real line.",
            ))
            added += 1
        services_added = 0
        for sort, (slug, name, general, keywords, desc, base, premium) in enumerate(SERVICES):
            svc = db.scalar(select(NumberService).where(NumberService.slug == slug))
            if svc is None:
                svc = NumberService(slug=slug, name=name, is_general=general, match_keywords=keywords, description=desc,
                                    sort_order=sort * 10, is_seeded=True)
                db.add(svc)
                db.flush()
                services_added += 1
            existing = {r.country_id for r in db.scalars(select(NumberServicePrice).where(NumberServicePrice.service_id == svc.id))}
            if None not in existing:
                db.add(NumberServicePrice(service_id=svc.id, country_id=None, currency="USD", activation_price=base[0],
                                          rental_7d_price=base[1], rental_30d_price=base[2]))
            for iso in PREMIUM:
                if by_iso[iso].id not in existing:
                    # 7-day rentals are left empty so they fall back to the default price.
                    db.add(NumberServicePrice(service_id=svc.id, country_id=by_iso[iso].id, currency="USD",
                                              activation_price=premium[0], rental_30d_price=premium[2]))
            for s_slug, iso in NOT_SOLD:
                if s_slug == slug and by_iso[iso].id not in existing:
                    db.add(NumberServicePrice(service_id=svc.id, country_id=by_iso[iso].id, currency="USD", is_active=False))
        proxies_added = proxies_synced = 0
        for name, iso, city, proto, ip_type, ip_ver, auth, rot, bw, days, price, stock in PROXIES:
            cents = int(Decimal(price) * 100)
            cid = by_iso[iso].id
            existing = db.scalar(select(ProxyProduct).where(ProxyProduct.name == name, ProxyProduct.country_id == cid))
            if existing is None and (name, iso) in LEGACY_PROXY_NAMES:
                existing = db.scalar(select(ProxyProduct).where(ProxyProduct.name == LEGACY_PROXY_NAMES[(name, iso)],
                                                                ProxyProduct.country_id == cid, ProxyProduct.is_seeded.is_(True)))
            if existing is not None:
                # Seeded listings follow the seed table: names without cities, every proxy at $8 or more.
                want = (name, city, cents, "USD", ip_ver)
                have = (existing.name, existing.city, existing.price, existing.currency, existing.ip_version.value)
                if existing.is_seeded and have != want:
                    existing.name, existing.city, existing.price, existing.currency = name, city, cents, "USD"
                    existing.ip_version = ProxyIPVersion(ip_ver)
                    proxies_synced += 1
                continue
            db.add(ProxyProduct(
                name=name, country_id=by_iso[iso].id, city=city, protocol=ProxyProtocol(proto), ip_type=ProxyIPType(ip_type),
                ip_version=ProxyIPVersion(ip_ver), auth_method=ProxyAuthMethod(auth), rotation=ProxyRotation(rot),
                bandwidth_gb=bw, duration_days=days, price=cents, currency="USD", stock=stock, provider="manual",
                is_seeded=True, notes=SEED_NOTE,
                description=("1 dedicated IPv6 address. Works only on sites that support IPv6." if ip_ver == "ipv6"
                             else "1 dedicated IP" if rot == "static" else "Rotating pool, new IP per request or session"),
            ))
            proxies_added += 1
        rdps_added = 0
        for name, iso, loc, fam, os_name, cpu, ram, disk, dtype, bw, admin, days, price, stock in RDPS:
            if db.scalar(select(RDPPlan.id).where(RDPPlan.name == name, RDPPlan.country_id == by_iso[iso].id)):
                continue
            db.add(RDPPlan(
                name=name, country_id=by_iso[iso].id, location=loc, os_family=OSFamily(fam), os_name=os_name, cpu_cores=cpu,
                ram_gb=ram, storage_gb=disk, storage_type=dtype, bandwidth_gb=bw, admin_access=admin, duration_days=days,
                price=int(Decimal(price) * 100), currency="USD", stock=stock, provider="manual", is_seeded=True, notes=SEED_NOTE,
            ))
            rdps_added += 1
        db.commit()
        print(f"Countries: {len(by_iso)}  |  seeded numbers added: {added}  |  number services: {services_added}  |  "
              f"proxy products: {proxies_added} (updated {proxies_synced})  |  RDP plans: {rdps_added}")
    finally:
        db.close()


def purge() -> None:
    db = SessionLocal()
    try:
        used = select(Order.phone_number_id).where(Order.phone_number_id.is_not(None))
        n = db.execute(delete(PhoneNumber).where(PhoneNumber.is_seeded.is_(True), PhoneNumber.id.notin_(used))).rowcount
        p = db.execute(delete(ProxyProduct).where(ProxyProduct.is_seeded.is_(True),
                                                  ProxyProduct.id.notin_(select(ProxyOrder.proxy_product_id)))).rowcount
        r = db.execute(delete(RDPPlan).where(RDPPlan.is_seeded.is_(True), RDPPlan.id.notin_(select(RDPOrder.rdp_plan_id)))).rowcount
        s = db.execute(delete(NumberService).where(
            NumberService.is_seeded.is_(True),
            NumberService.id.notin_(select(Order.number_service_id).where(Order.number_service_id.is_not(None))))).rowcount
        db.commit()
        print(f"Deleted {n} numbers, {p} proxy products, {r} RDP plans and {s} number services "
              "(seeded rows with orders were kept; archive or deactivate them in Admin).")
    finally:
        db.close()


if __name__ == "__main__":
    purge() if "--purge" in sys.argv else seed()
