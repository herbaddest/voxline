"""Create or promote an administrator.

Usage (from backend/):
    python -m scripts.create_admin admin@example.com "Admin Name"
    (prompts for a password; or set ADMIN_PASSWORD in the environment)
"""
import getpass
import os
import sys

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, select

from core.security import hash_password
from database import SessionLocal
from models.user import User, UserRole
from services.wallet_service import get_or_create_wallet


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    try:
        email = validate_email(sys.argv[1].strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError as e:
        sys.exit(f"Invalid email: {e}")
    name = sys.argv[2] if len(sys.argv) > 2 else "Administrator"
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(func.lower(User.email) == email))
        if user:
            user.role = UserRole.admin
            user.is_active = True
            print(f"Promoted existing user {email} to admin.")
        else:
            password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password (min 8 chars, letters+numbers): ")
            if len(password) < 8:
                sys.exit("Password too short")
            user = User(email=email, full_name=name, password_hash=hash_password(password), role=UserRole.admin)
            db.add(user)
            db.flush()
            get_or_create_wallet(db, user.id)
            print(f"Created admin {email}.")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
