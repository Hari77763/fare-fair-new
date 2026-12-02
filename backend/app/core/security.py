import base64
import hashlib
import hmac
import os
import secrets
import time
from datetime import UTC, datetime, timedelta

import jwt
from cryptography.fernet import Fernet
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db

settings = get_settings()


# ---- passwords (scrypt, stdlib) ----
def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_b64, digest_b64 = stored.split("$")
        salt, expected = base64.b64decode(salt_b64), base64.b64decode(digest_b64)
    except ValueError:
        return False
    actual = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return hmac.compare_digest(actual, expected)


# ---- tokens ----
def create_access_token(user_id: int, role: str) -> str:
    exp = datetime.now(UTC) + timedelta(minutes=settings.jwt_expire_minutes)
    return jwt.encode({"sub": str(user_id), "role": role, "exp": exp}, settings.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(401, "Invalid or expired token") from exc


def random_token(n: int = 24) -> str:
    return secrets.token_urlsafe(n)


def random_otp() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ---- supplier credential encryption ----
def _fernet() -> Fernet:
    key = settings.credentials_key
    if not key:  # derive a stable dev key from the JWT secret; set CREDENTIALS_KEY in production
        key = base64.urlsafe_b64encode(hashlib.sha256(settings.jwt_secret.encode()).digest()).decode()
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str:
    return _fernet().decrypt(value.encode()).decode()


# ---- webhook signatures ----
def sign_payload(payload: bytes, secret: str | None = None) -> str:
    return hmac.new((secret or settings.payment_webhook_secret).encode(), payload, hashlib.sha256).hexdigest()


def verify_signature(payload: bytes, signature: str, secret: str | None = None) -> bool:
    return hmac.compare_digest(sign_payload(payload, secret), signature or "")


# ---- request auth dependencies ----
def _bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    return header[7:] if header.lower().startswith("bearer ") else None


def optional_user(request: Request, db: Session = Depends(get_db)):
    from app.models import User

    token = _bearer(request)
    if not token:
        return None
    claims = decode_token(token)
    user = db.get(User, int(claims["sub"]))
    return user if user and user.is_active else None


def current_user(user=Depends(optional_user)):
    if not user:
        raise HTTPException(401, "Sign in required")
    return user


def require_roles(*roles: str):
    def dep(user=Depends(current_user)):
        if user.role not in roles:
            raise HTTPException(403, "You do not have access to this area")
        return user

    return dep


# ---- in-process rate limiter (swap for Redis in multi-instance deployments) ----
_hits: dict[str, list[float]] = {}


def rate_limit(request: Request, limit: int, bucket: str = "api") -> None:
    ip = request.client.host if request.client else "unknown"
    key = f"{bucket}:{ip}"
    now = time.monotonic()
    window = [t for t in _hits.get(key, []) if now - t < 60]
    if len(window) >= limit:
        raise HTTPException(429, "Too many requests. Please slow down and try again shortly.")
    window.append(now)
    _hits[key] = window
