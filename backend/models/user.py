import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.base import TimestampMixin, str_enum


class UserRole(str, enum.Enum):
    user = "user"
    admin = "admin"


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # False for accounts created with Google: they hold a random hash until the customer sets a password.
    has_password: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)
    # Google account ID ("sub"), set when the customer first signs in with Google.
    google_sub: Mapped[str | None] = mapped_column(String(64), unique=True)
    role: Mapped[UserRole] = mapped_column(str_enum(UserRole, "user_role"), default=UserRole.user, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Incremented to invalidate all existing sessions (password change, admin lock).
    token_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    wallet = relationship("Wallet", back_populates="user", uselist=False, cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="user", foreign_keys="Order.user_id")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")

    @property
    def google_linked(self) -> bool:
        return self.google_sub is not None

    @property
    def is_admin(self) -> bool:
        return self.role == UserRole.admin
