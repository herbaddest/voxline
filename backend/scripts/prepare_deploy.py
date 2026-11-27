"""First-start setup for hosts without a shell (Render free). Safe to run on every start.

Runs after `alembic upgrade head` in deploy/render/start.sh. See services/setup_service.py for the steps:
Supabase Data API lockdown, seed on an empty database, and the ADMIN_EMAIL/ADMIN_PASSWORD admin account.

    python -m scripts.prepare_deploy
"""
from services.setup_service import run_setup

if __name__ == "__main__":
    r = run_setup(migrate=False)
    if r["supabase_locked_tables"] is not None:
        print(f"Supabase Data API locked out; row level security on {r['supabase_locked_tables']} new tables.")
    if r["seeded"]:
        print("Empty database: seeded.")
    if r["admin_created"]:
        print(f"Created admin {r['admin_created']}.")
