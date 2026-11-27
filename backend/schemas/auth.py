from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from models.user import UserRole
from schemas.common import ORMModel


PASSWORD_MIN_LENGTH = 6
PASSWORD_RULES = "at least 6 characters with letters, numbers and a symbol (for example ! @ # $ %)"


def _check_password(v: str) -> str:
    """Account passwords: 6+ characters mixing letters, numbers and symbols. The sign-up form shows the same rules live."""
    missing = []
    if len(v) < PASSWORD_MIN_LENGTH:
        missing.append(f"at least {PASSWORD_MIN_LENGTH} characters")
    if not any(c.isalpha() for c in v):
        missing.append("a letter")
    if not any(c.isdigit() for c in v):
        missing.append("a number")
    if not any(not c.isalnum() and not c.isspace() for c in v):
        missing.append("a symbol such as ! @ # $ %")
    if missing:
        listed = missing[0] if len(missing) == 1 else ", ".join(missing[:-1]) + " and " + missing[-1]
        raise ValueError(f"Password needs {listed}")
    return v


class RegisterIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(max_length=128)

    _pw = field_validator("password")(_check_password)

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        return " ".join(v.split())


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(ORMModel):
    id: int
    email: EmailStr
    full_name: str
    phone: str | None
    role: UserRole
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None
    has_password: bool = True
    google_linked: bool = False


class AuthOut(BaseModel):
    user: UserOut
    access_token: str
    token_type: str = "bearer"


class AccountUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=32, pattern=r"^\+?[0-9 ()-]{6,32}$")


class PasswordChangeIn(BaseModel):
    # Not needed by accounts created with Google that have never set a password.
    current_password: str | None = Field(default=None, max_length=128)
    new_password: str = Field(max_length=128)

    _pw = field_validator("new_password")(_check_password)
