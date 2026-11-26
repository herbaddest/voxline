from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from models.user import UserRole
from schemas.common import ORMModel


def _check_password(v: str) -> str:
    if len(v) < 8:
        raise ValueError("Password must be at least 8 characters")
    if v.isdigit() or v.isalpha():
        raise ValueError("Password must contain both letters and numbers")
    return v


class RegisterIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)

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


class AuthOut(BaseModel):
    user: UserOut
    access_token: str
    token_type: str = "bearer"


class AccountUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=32, pattern=r"^\+?[0-9 ()-]{6,32}$")


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    _pw = field_validator("new_password")(_check_password)
