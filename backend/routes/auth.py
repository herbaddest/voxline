from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.config import settings
from core.deps import get_current_user
from core.security import create_access_token, hash_password, verify_password
from core.time import utcnow
from database import get_db
from models.user import User
from schemas.auth import AuthOut, LoginIn, RegisterIn, UserOut
from schemas.common import Message
from services.notification_service import notify
from services.wallet_service import get_or_create_wallet

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

# Pre-computed hash so login timing does not reveal whether an email exists.
_DUMMY_HASH = hash_password("timing-equaliser-1")


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        settings.COOKIE_NAME, token, httponly=True, secure=settings.COOKIE_SECURE, samesite="lax",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, domain=settings.COOKIE_DOMAIN, path="/",
    )


@router.post("/register", response_model=AuthOut, status_code=status.HTTP_201_CREATED)
def register(data: RegisterIn, response: Response, db: Session = Depends(get_db)):
    email = data.email.lower()
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(email=email, full_name=data.full_name, password_hash=hash_password(data.password), last_login_at=utcnow())
    db.add(user)
    db.flush()
    get_or_create_wallet(db, user.id)
    notify(db, user.id, "system", "Welcome to Voxline",
           "Your account is ready. Add funds to your wallet, then choose a number.", "/numbers")
    db.commit()
    token = create_access_token(user.id, user.token_version)
    _set_session_cookie(response, token)
    return AuthOut(user=UserOut.model_validate(user), access_token=token)


@router.post("/login", response_model=AuthOut)
def login(data: LoginIn, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(func.lower(User.email) == data.email.lower()))
    if user is None:
        verify_password(data.password, _DUMMY_HASH)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not verify_password(data.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been suspended. Contact support.")
    user.last_login_at = utcnow()
    db.commit()
    token = create_access_token(user.id, user.token_version)
    _set_session_cookie(response, token)
    return AuthOut(user=UserOut.model_validate(user), access_token=token)


@router.post("/logout", response_model=Message)
def logout(response: Response):
    response.delete_cookie(settings.COOKIE_NAME, path="/", domain=settings.COOKIE_DOMAIN)
    return Message(detail="Signed out")


@router.post("/logout-all", response_model=Message)
def logout_all(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.token_version += 1
    db.commit()
    response.delete_cookie(settings.COOKIE_NAME, path="/", domain=settings.COOKIE_DOMAIN)
    return Message(detail="Signed out of all sessions")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
