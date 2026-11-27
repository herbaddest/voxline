"""Sign in with Google (OAuth 2.0 authorisation-code flow with PKCE).

GET /api/auth/providers          → which sign-in methods the site offers ({"google": true|false})
GET /api/auth/google/start       → remembers where to return to, then sends the browser to Google
GET /api/auth/google/callback    → Google sends the browser back here; we sign the customer in and redirect

The callback swaps the one-time code for an ID token directly with Google over HTTPS using the client secret, so
the token comes from Google itself (signature checks are only needed for tokens received from third parties);
we still check its issuer, audience, expiry and that Google has verified the email address.

Accounts are matched by Google account ID first, then by verified email, so a customer who signed up with a
password can also use Google with the same address. New customers get an account and a wallet straight away.
"""
import base64
import hashlib
import logging
import secrets
import time
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.config import settings
from core.security import create_access_token, hash_password
from core.time import utcnow
from database import get_db
from models.user import User
from routes.auth import _set_session_cookie
from services.notification_service import notify
from services.wallet_service import get_or_create_wallet

log = logging.getLogger("voxline.google")
router = APIRouter(prefix="/api/auth", tags=["Authentication"])

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
STATE_COOKIE = "voxline_google"
STATE_PATH = "/api/auth/google"
STATE_TTL = 600  # seconds the customer has to finish on Google's page


class GoogleSignInError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code


def _redirect_uri() -> str:
    return f"{settings.public_api_base}/api/auth/google/callback"


def _safe_next(next_path: str | None) -> str:
    if next_path and next_path.startswith("/") and not next_path.startswith("//") and "\\" not in next_path:
        return next_path[:500]
    return ""


def _back_to_login(code: str, next_path: str = "") -> RedirectResponse:
    query = {"error": code, **({"next": next_path} if next_path else {})}
    res = RedirectResponse(f"/login?{urlencode(query)}", status_code=303)
    res.delete_cookie(STATE_COOKIE, path=STATE_PATH)
    return res


@router.get("/providers")
def providers() -> dict:
    return {"google": settings.google_enabled}


@router.get("/google/start")
def google_start(next: str | None = Query(default=None, max_length=500)):
    next_path = _safe_next(next)
    if not settings.google_enabled:
        return _back_to_login("google_unavailable", next_path)
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID.strip(),
        "redirect_uri": _redirect_uri(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    res = RedirectResponse(f"{AUTH_URL}?{urlencode(params)}", status_code=303)
    # Signed, short-lived and only sent back to /api/auth/google/*. SameSite=Lax still sends it on Google's redirect.
    cookie = jwt.encode({"st": state, "cv": verifier, "nx": next_path, "exp": int(time.time()) + STATE_TTL},
                        settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    res.set_cookie(STATE_COOKIE, cookie, max_age=STATE_TTL, httponly=True, secure=settings.COOKIE_SECURE,
                   samesite="lax", path=STATE_PATH)
    return res


def exchange_code(code: str, verifier: str) -> dict:
    """Swap the one-time code for Google's tokens and return the ID token's claims. Separate for tests."""
    try:
        r = httpx.post(TOKEN_URL, timeout=15, data={
            "code": code,
            "client_id": settings.GOOGLE_CLIENT_ID.strip(),
            "client_secret": settings.GOOGLE_CLIENT_SECRET.strip(),
            "redirect_uri": _redirect_uri(),
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        })
    except httpx.HTTPError as exc:
        raise GoogleSignInError("google_failed", f"token request failed: {exc}") from exc
    if r.status_code != 200:
        raise GoogleSignInError("google_failed", f"token endpoint {r.status_code}: {r.text[:300]}")
    id_token = r.json().get("id_token")
    if not id_token:
        raise GoogleSignInError("google_failed", "no id_token in the token response")
    try:
        # Received directly from Google over TLS (see module docstring), so only the claims are checked.
        return jwt.decode(id_token, options={"verify_signature": False, "verify_aud": False, "verify_exp": False})
    except jwt.PyJWTError as exc:
        raise GoogleSignInError("google_failed", f"unreadable id_token: {exc}") from exc


def _check_claims(claims: dict) -> None:
    if claims.get("iss") not in ISSUERS:
        raise GoogleSignInError("google_failed", f"unexpected issuer {claims.get('iss')!r}")
    aud = claims.get("aud")
    if settings.GOOGLE_CLIENT_ID.strip() not in (aud if isinstance(aud, list) else [aud]):
        raise GoogleSignInError("google_failed", "token issued for another client")
    if int(claims.get("exp", 0)) < time.time() - 60:
        raise GoogleSignInError("google_failed", "token expired")
    if not claims.get("sub") or not claims.get("email"):
        raise GoogleSignInError("google_failed", "token has no account ID or email")
    if claims.get("email_verified") not in (True, "true"):
        raise GoogleSignInError("google_unverified")


def sign_in_with_google(db: Session, claims: dict) -> User:
    _check_claims(claims)
    sub, email = str(claims["sub"]), str(claims["email"]).strip().lower()
    user = db.scalar(select(User).where(User.google_sub == sub))
    if user is None:
        user = db.scalar(select(User).where(func.lower(User.email) == email))
        if user is not None:
            if user.google_sub and user.google_sub != sub:
                raise GoogleSignInError("google_conflict")
            user.google_sub = sub  # link Google to the existing account with this verified email
    if user is not None:
        if not user.is_active:
            raise GoogleSignInError("google_suspended")
        user.last_login_at = utcnow()
        db.commit()
        return user

    name = " ".join(str(claims.get("name") or "").split())[:120]
    if len(name) < 2:
        name = email.split("@")[0][:120].ljust(2, "_")
    user = User(email=email, full_name=name, google_sub=sub, has_password=False,
                password_hash=hash_password(secrets.token_urlsafe(32)), last_login_at=utcnow())
    db.add(user)
    db.flush()
    get_or_create_wallet(db, user.id)
    notify(db, user.id, "system", "Welcome to Voxline",
           "Your account is ready. Add funds to your wallet, then choose a number.", "/numbers")
    db.commit()
    return user


@router.get("/google/callback")
def google_callback(request: Request, state: str | None = None, code: str | None = None, error: str | None = None,
                    db: Session = Depends(get_db)):
    try:
        saved = jwt.decode(request.cookies.get(STATE_COOKIE, ""), settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.PyJWTError:
        saved = None  # missing, tampered with or older than 10 minutes
    next_path = _safe_next(saved.get("nx")) if saved else ""
    if error:  # e.g. access_denied when the customer presses Cancel on Google's page
        return _back_to_login("google_cancelled", next_path)
    if not settings.google_enabled:
        return _back_to_login("google_unavailable", next_path)
    if not saved or not state or not code or not secrets.compare_digest(str(saved.get("st", "")), state):
        return _back_to_login("google_expired", next_path)
    try:
        user = sign_in_with_google(db, exchange_code(code, str(saved.get("cv", ""))))
    except GoogleSignInError as exc:
        db.rollback()
        if exc.code == "google_failed":
            log.warning("Google sign-in failed: %s", exc)
        return _back_to_login(exc.code, next_path)

    destination = next_path or ("/admin" if user.is_admin else "/dashboard")
    res = RedirectResponse(destination, status_code=303)
    res.delete_cookie(STATE_COOKIE, path=STATE_PATH)
    _set_session_cookie(res, create_access_token(user.id, user.token_version))
    return res
