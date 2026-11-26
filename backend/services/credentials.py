"""Encryption for service credentials (proxy logins, RDP passwords).

Credentials are stored as Fernet tokens (AES-128-CBC + HMAC-SHA256). The plaintext only exists in
memory while an administrator saves it or while its owner views it through the dedicated endpoint.
"""
import base64
import hashlib
import json
import logging
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from core.config import settings

log = logging.getLogger("voxline.credentials")


@lru_cache
def _fernet() -> Fernet:
    key = settings.CREDENTIALS_ENCRYPTION_KEY.strip()
    if not key:
        # Development fallback only (production refuses to start without a key — see core/config.py).
        log.warning("CREDENTIALS_ENCRYPTION_KEY not set; deriving a development key from SECRET_KEY")
        key = base64.urlsafe_b64encode(hashlib.sha256(("creds:" + settings.SECRET_KEY).encode()).digest()).decode()
    return Fernet(key.encode())


def encrypt(data: dict) -> str:
    return _fernet().encrypt(json.dumps(data, separators=(",", ":")).encode()).decode()


def decrypt(token: str | None) -> dict | None:
    if not token:
        return None
    try:
        return json.loads(_fernet().decrypt(token.encode()))
    except (InvalidToken, ValueError):
        log.error("Could not decrypt stored credentials (wrong CREDENTIALS_ENCRYPTION_KEY?)")
        return None
