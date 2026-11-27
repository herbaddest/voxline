"""First-start setup for hosts without a shell (Render free). Safe to run on every start.

1. On Supabase: locks the tables away from Supabase's public Data API. Supabase publishes the `public` schema
   to its `anon` and `authenticated` roles, but Voxline never uses that API; all access goes through FastAPI.
2. Empty database: runs the seed (countries, number services, prices, sample listings).
3. ADMIN_EMAIL + ADMIN_PASSWORD set and that account missing: creates the admin. It never changes an existing password.

    python -m scripts.prepare_deploy
"""
import os

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, select, text

from core.security import hash_password
from database import SessionLocal, engine
from models import Country, User, UserRole
from services.wallet_service import get_or_create_wallet

API_ROLES = ("anon", "authenticated")


def lock_supabase_api() -> None:
    with engine.begin() as conn:
        present = conn.scalars(text("SELECT rolname FROM pg_roles WHERE rolname = ANY(:r)"), {"r": list(API_ROLES)}).all()
        if not present:
            return
        roles = ", ".join(present)
        for kind in ("TABLES", "SEQUENCES", "FUNCTIONS"):
            conn.execute(text(f"REVOKE ALL ON ALL {kind} IN SCHEMA public FROM {roles}"))
            conn.execute(text(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON {kind} FROM {roles}"))
        # Row level security with no policies: blocks the API roles even if a grant comes back.
        # Voxline connects as the table owner, which is not affected.
        tables = conn.scalars(text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tableowner = current_user AND NOT rowsecurity"
        )).all()
        for t in tables:
            conn.execute(text(f'ALTER TABLE public."{t}" ENABLE ROW LEVEL SECURITY'))
        print(f"Supabase Data API locked out ({roles}); row level security on {len(tables)} new tables.")


def seed_if_empty() -> None:
    with SessionLocal() as db:
        if db.scalar(select(func.count(Country.id))):
            return
    from scripts.seed import seed
    print("Empty database: seeding.")
    seed()


def bootstrap_admin() -> None:
    email, password = os.environ.get("ADMIN_EMAIL", "").strip(), os.environ.get("ADMIN_PASSWORD", "")
    if not email or not password:
        return
    try:
        email = validate_email(email, check_deliverability=False).normalized.lower()
    except EmailNotValidError as e:
        print(f"ADMIN_EMAIL ignored: {e}")
        return
    if len(password) < 8:
        print("ADMIN_PASSWORD ignored: use at least 8 characters.")
        return
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(func.lower(User.email) == email)):
            return
        user = User(email=email, full_name=os.environ.get("ADMIN_NAME", "Administrator"),
                    password_hash=hash_password(password), role=UserRole.admin)
        db.add(user)
        db.flush()
        get_or_create_wallet(db, user.id)
        db.commit()
        print(f"Created admin {email}.")


if __name__ == "__main__":
    lock_supabase_api()
    seed_if_empty()
    bootstrap_admin()
