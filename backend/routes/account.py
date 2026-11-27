from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from core.config import settings
from core.deps import get_current_user
from core.security import create_access_token, hash_password, verify_password
from database import get_db
from models.notification import Notification
from models.user import User
from schemas.auth import AccountUpdateIn, PasswordChangeIn, UserOut
from schemas.common import Message, Page
from schemas.notifications import NotificationOut

router = APIRouter(prefix="/api/account", tags=["Account"])


@router.get("", response_model=UserOut)
def get_account(user: User = Depends(get_current_user)):
    return user


@router.patch("", response_model=UserOut)
def update_account(data: AccountUpdateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "full_name" and value is not None:
            value = " ".join(value.split())
        setattr(user, field, value or None if field == "phone" else value)
    db.commit()
    return user


@router.post("/password", response_model=Message)
def change_password(data: PasswordChangeIn, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.has_password and not verify_password(data.current_password or "", user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    user.password_hash = hash_password(data.new_password)
    user.has_password = True
    user.token_version += 1  # signs out other sessions
    db.commit()
    response.set_cookie(settings.COOKIE_NAME, create_access_token(user.id, user.token_version), httponly=True,
                        secure=settings.COOKIE_SECURE, samesite="lax", max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
                        domain=settings.COOKIE_DOMAIN, path="/")
    return Message(detail="Password updated. Other sessions have been signed out.")


@router.get("/notifications", response_model=Page[NotificationOut])
def list_notifications(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), unread_only: bool = False,
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(Notification.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.get("/notifications/unread-count")
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    n = db.scalar(select(func.count(Notification.id)).where(Notification.user_id == user.id, Notification.is_read.is_(False)))
    return {"unread": n}


@router.post("/notifications/read-all", response_model=Message)
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False)).values(is_read=True))
    db.commit()
    return Message(detail="All notifications marked as read")
