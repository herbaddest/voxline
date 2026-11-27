"""Self-setup for hosts without a shell (Render free, Vercel). Every step is safe to repeat.

* ensure_schema       apply pending Alembic migrations (in-process, no CLI needed)
* lock_supabase_api   keep Supabase's public Data API (anon/authenticated roles) away from Voxline's tables
* seed_if_empty       empty database → countries, number services, prices and sample listings
* bootstrap_admin     ADMIN_EMAIL + ADMIN_PASSWORD set and that account missing → create it (never resets a password)
"""
import logging
import os
from pathlib import Path

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, select, text

from core.security import hash_password
from database import SessionLocal, engine
from models import Country, User, UserRole
from services.wallet_service import get_or_create_wallet

log = logging.getLogger("voxline.setup")
BACKEND_DIR = Path(__file__).resolve().parent.parent
API_ROLES = ("anon", "authenticated")


def _alembic_config():
    from alembic.config import Config

    cfg = Config()  # no ini file: keeps the app's logging untouched
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return cfg


def ensure_schema() -> str | None:
    """Upgrade to the latest migration if needed. Returns the new revision, or None when already current."""
    from alembic import command
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory

    cfg = _alembic_config()
    head = ScriptDirectory.from_config(cfg).get_current_head()
    with engine.connect() as conn:
        current = MigrationContext.configure(conn).get_current_revision()
    if current == head:
        return None
    log.info("migrating database %s -> %s", current, head)
    command.upgrade(cfg, "head")
    return head


def lock_supabase_api() -> int | None:
    """Returns the number of tables newly put under row level security, or None when not on Supabase."""
    with engine.begin() as conn:
        present = conn.scalars(text("SELECT rolname FROM pg_roles WHERE rolname = ANY(:r)"), {"r": list(API_ROLES)}).all()
        if not present:
            return None
        roles = ", ".join(present)
        for kind in ("TABLES", "SEQUENCES", "FUNCTIONS"):
            conn.execute(text(f"REVOKE ALL ON ALL {kind} IN SCHEMA public FROM {roles}"))
            conn.execute(text(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON {kind} FROM {roles}"))
        # Row level security without policies blocks the API roles even if a grant comes back.
        # Voxline connects as the table owner, which RLS does not restrict.
        tables = conn.scalars(text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tableowner = current_user AND NOT rowsecurity"
        )).all()
        for t in tables:
            conn.execute(text(f'ALTER TABLE public."{t}" ENABLE ROW LEVEL SECURITY'))
        return len(tables)


def seed_if_empty() -> bool:
    with SessionLocal() as db:
        if db.scalar(select(func.count(Country.id))):
            return False
    from scripts.seed import seed

    seed()
    return True


def bootstrap_admin() -> str | None:
    email, password = os.environ.get("ADMIN_EMAIL", "").strip(), os.environ.get("ADMIN_PASSWORD", "")
    if not email or not password:
        return None
    try:
        email = validate_email(email, check_deliverability=False).normalized.lower()
    except EmailNotValidError as e:
        log.warning("ADMIN_EMAIL ignored: %s", e)
        return None
    if len(password) < 8:
        log.warning("ADMIN_PASSWORD ignored: use at least 8 characters.")
        return None
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(func.lower(User.email) == email)):
            return None
        user = User(email=email, full_name=os.environ.get("ADMIN_NAME", "Administrator"),
                    password_hash=hash_password(password), role=UserRole.admin)
        db.add(user)
        db.flush()
        get_or_create_wallet(db, user.id)
        db.commit()
        return email


def run_setup(migrate: bool = True) -> dict:
    result: dict = {}
    if migrate:
        result["migrated_to"] = ensure_schema()
    result["supabase_locked_tables"] = lock_supabase_api()
    result["seeded"] = seed_if_empty()
    result["admin_created"] = bootstrap_admin()
    return result
