import re
from datetime import date, timedelta

import httpx
import pyotp
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import (
    create_access_token, current_user, decrypt_secret, encrypt_secret, hash_password, hash_token, random_otp,
    random_token, rate_limit, verify_password,
)
from app.core.timeutil import ensure_utc, now
from app.models import AuthToken, LoyaltyTransaction, SavedPassenger, User
from app.services.notify import audit, notify

router = APIRouter(prefix="/auth", tags=["auth"])
me_router = APIRouter(prefix="/me", tags=["account"])
settings = get_settings()
PASSWORD_RE = re.compile(r"^(?=.*[A-Za-z])(?=.*\d).{8,100}$")


def tier(points: int) -> str:
    return "Gold" if points >= 5000 else "Silver" if points >= 1000 else "Blue"


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "phone": u.phone, "role": u.role, "preferences": u.preferences or {},
            "loyalty_points": u.loyalty_points, "tier": tier(u.loyalty_points), "referral_code": u.referral_code,
            "mfa_enabled": u.mfa_enabled, "is_student": u.is_student, "mfa_recommended": u.role in ("admin", "support") and not u.mfa_enabled}


def session(u: User) -> dict:
    return {"token": create_access_token(u.id, u.role), "user": user_out(u)}


class RegisterIn(BaseModel):
    email: EmailStr
    password: str
    name: str = Field(min_length=2, max_length=120)
    phone: str | None = Field(None, pattern=r"^\+?\d{10,14}$")
    referral_code: str | None = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str
    mfa_code: str | None = None


@router.post("/register")
def register(p: RegisterIn, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, 10, "auth")
    if not PASSWORD_RE.match(p.password):
        raise HTTPException(400, "Password must be at least 8 characters and include a letter and a number")
    if db.scalar(select(User.id).where(func.lower(User.email) == p.email.lower())):
        raise HTTPException(409, "An account with this email already exists")
    user = User(email=p.email.lower(), name=p.name.strip(), phone=p.phone, password_hash=hash_password(p.password),
                referral_code=random_token(6)[:8].upper())
    if p.referral_code:
        ref_user = db.scalar(select(User).where(User.referral_code == p.referral_code.strip().upper()))
        if ref_user:
            user.referred_by = ref_user.id
            user.loyalty_points += 200
            ref_user.loyalty_points += 200
            db.add_all([LoyaltyTransaction(user_id=ref_user.id, points=200, reason="referral")])
    db.add(user)
    db.flush()
    if p.referral_code and user.referred_by:
        db.add(LoyaltyTransaction(user_id=user.id, points=200, reason="referral_welcome"))
    audit(db, user, "auth.register", "user", user.id)
    db.commit()
    return session(user)


@router.post("/login")
def login(p: LoginIn, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, 10, "auth")
    user = db.scalar(select(User).where(func.lower(User.email) == p.email.lower()))
    if not user or not user.password_hash or not verify_password(p.password, user.password_hash) or not user.is_active:
        raise HTTPException(401, "Incorrect email or password")
    if user.mfa_enabled:
        if not p.mfa_code:
            raise HTTPException(401, detail={"code": "mfa_required", "message": "Enter your authenticator code"})
        if not pyotp.TOTP(decrypt_secret(user.mfa_secret)).verify(p.mfa_code, valid_window=1):
            raise HTTPException(401, "Incorrect authenticator code")
    audit(db, user, "auth.login", "user", user.id)
    db.commit()
    return session(user)


class OtpRequestIn(BaseModel):
    phone: str = Field(pattern=r"^\+?\d{10,14}$")


class OtpVerifyIn(OtpRequestIn):
    otp: str = Field(pattern=r"^\d{6}$")
    name: str | None = None


@router.post("/otp/request")
def otp_request(p: OtpRequestIn, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, 5, "otp")
    code = random_otp()
    db.add(AuthToken(purpose="otp", subject=p.phone, token_hash=hash_token(code), expires_at=now() + timedelta(minutes=10)))
    notify(db, user_id=None, to=p.phone, kind="otp", subject="Your FareFair sign-in code", body=f"Your code is {code}", channel="sms")
    db.commit()
    out = {"sent": True, "message": "If the number is valid, a code has been sent."}
    if settings.dev_return_otp and settings.environment == "development":
        out["dev_otp"] = code  # development only: no SMS provider is connected
    return out


@router.post("/otp/verify")
def otp_verify(p: OtpVerifyIn, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, 10, "otp")
    tokens = db.scalars(select(AuthToken).where(AuthToken.purpose == "otp", AuthToken.subject == p.phone, AuthToken.used.is_(False))
                        .order_by(AuthToken.id.desc()).limit(3)).all()
    match = next((t for t in tokens if t.token_hash == hash_token(p.otp) and ensure_utc(t.expires_at) > now()), None)
    if not match:
        raise HTTPException(400, "That code is incorrect or has expired")
    match.used = True
    user = db.scalar(select(User).where(User.phone == p.phone))
    if not user:
        user = User(email=f"{p.phone.lstrip('+')}@phone.farefair.invalid", name=p.name or "Traveller", phone=p.phone,
                    referral_code=random_token(6)[:8].upper())
        db.add(user)
    db.commit()
    return session(user)


class GoogleIn(BaseModel):
    id_token: str


@router.post("/google")
async def google_login(p: GoogleIn, db: Session = Depends(get_db)):
    if not settings.google_client_id:
        raise HTTPException(501, "Google sign-in is not configured on this server")
    async with httpx.AsyncClient(timeout=5) as client:
        r = await client.get("https://oauth2.googleapis.com/tokeninfo", params={"id_token": p.id_token})
    if r.status_code != 200:
        raise HTTPException(401, "Google could not verify this sign-in")
    info = r.json()
    if info.get("aud") != settings.google_client_id or info.get("email_verified") not in ("true", True):
        raise HTTPException(401, "Google sign-in could not be verified")
    user = db.scalar(select(User).where(User.google_sub == info["sub"])) or db.scalar(select(User).where(User.email == info["email"].lower()))
    if not user:
        user = User(email=info["email"].lower(), name=info.get("name", "Traveller"), google_sub=info["sub"], referral_code=random_token(6)[:8].upper())
        db.add(user)
    user.google_sub = user.google_sub or info["sub"]
    db.commit()
    return session(user)


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str
    new_password: str


@router.post("/password/forgot")
def forgot(p: ForgotIn, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, 5, "reset")
    user = db.scalar(select(User).where(func.lower(User.email) == p.email.lower()))
    out = {"message": "If an account exists for this email, a reset link has been sent."}
    if user:
        token = random_token(32)
        db.add(AuthToken(purpose="reset", subject=user.email, token_hash=hash_token(token), expires_at=now() + timedelta(hours=1)))
        notify(db, user_id=user.id, to=user.email, kind="password_reset", subject="Reset your FareFair password",
               body=f"Use this token to reset your password within one hour: {token}")
        db.commit()
        if settings.dev_return_reset_token and settings.environment == "development":
            out["dev_token"] = token
    return out


@router.post("/password/reset")
def reset(p: ResetIn, db: Session = Depends(get_db)):
    if not PASSWORD_RE.match(p.new_password):
        raise HTTPException(400, "Password must be at least 8 characters and include a letter and a number")
    t = db.scalar(select(AuthToken).where(AuthToken.purpose == "reset", AuthToken.token_hash == hash_token(p.token), AuthToken.used.is_(False)))
    if not t or ensure_utc(t.expires_at) < now():
        raise HTTPException(400, "This reset link is invalid or has expired")
    user = db.scalar(select(User).where(User.email == t.subject))
    user.password_hash = hash_password(p.new_password)
    t.used = True
    db.commit()
    return {"message": "Password updated. You can sign in now."}


@router.post("/mfa/setup")
def mfa_setup(user: User = Depends(current_user), db: Session = Depends(get_db)):
    secret = pyotp.random_base32()
    user.mfa_secret = encrypt_secret(secret)
    db.commit()
    return {"secret": secret, "otpauth_uri": pyotp.TOTP(secret).provisioning_uri(user.email, issuer_name="FareFair")}


class MfaIn(BaseModel):
    code: str


@router.post("/mfa/enable")
def mfa_enable(p: MfaIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not user.mfa_secret or not pyotp.TOTP(decrypt_secret(user.mfa_secret)).verify(p.code, valid_window=1):
        raise HTTPException(400, "That code is not correct")
    user.mfa_enabled = True
    audit(db, user, "auth.mfa_enabled", "user", user.id)
    db.commit()
    return {"mfa_enabled": True}


# ---- account ----
class ProfileIn(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    phone: str | None = Field(None, pattern=r"^\+?\d{10,14}$")
    preferences: dict | None = None


@me_router.get("")
def me(user: User = Depends(current_user)):
    return user_out(user)


@me_router.patch("")
def update_me(p: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if p.name:
        user.name = p.name
    if p.phone:
        user.phone = p.phone
    if p.preferences is not None:
        allowed = {"cabin", "seat", "frequent_flyer", "notify_email", "notify_sms", "notify_whatsapp", "language", "currency"}
        user.preferences = {**(user.preferences or {}), **{k: v for k, v in p.preferences.items() if k in allowed}}
    db.commit()
    return user_out(user)


class PassengerSaveIn(BaseModel):
    first_name: str
    middle_name: str | None = None
    last_name: str
    date_of_birth: date
    gender: str | None = None
    nationality: str | None = Field(None, min_length=2, max_length=2)
    passport_number: str | None = None
    passport_expiry: date | None = None
    frequent_flyer: str | None = None
    consent: bool


def passenger_out(p: SavedPassenger) -> dict:
    return {"id": p.id, "first_name": p.first_name, "middle_name": p.middle_name, "last_name": p.last_name,
            "date_of_birth": p.date_of_birth.isoformat(), "gender": p.gender, "nationality": p.nationality,
            "passport_last4": decrypt_secret(p.passport_number_enc)[-4:] if p.passport_number_enc else None,
            "passport_expiry": p.passport_expiry.isoformat() if p.passport_expiry else None, "frequent_flyer": p.frequent_flyer}


@me_router.get("/passengers")
def list_passengers(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [passenger_out(p) for p in db.scalars(select(SavedPassenger).where(SavedPassenger.user_id == user.id))]


@me_router.post("/passengers")
def save_passenger(p: PassengerSaveIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not p.consent:
        raise HTTPException(400, "Consent is required to store passenger details")
    row = SavedPassenger(user_id=user.id, first_name=p.first_name, middle_name=p.middle_name, last_name=p.last_name,
                         date_of_birth=p.date_of_birth, gender=p.gender, nationality=p.nationality,
                         passport_number_enc=encrypt_secret(p.passport_number) if p.passport_number else None,
                         passport_expiry=p.passport_expiry, frequent_flyer=p.frequent_flyer)
    db.add(row)
    db.commit()
    return passenger_out(row)


@me_router.delete("/passengers/{pid}")
def delete_passenger(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(SavedPassenger, pid)
    if not row or row.user_id != user.id:
        raise HTTPException(404, "Not found")
    db.delete(row)
    db.commit()
    return {"deleted": True}


@me_router.get("/loyalty")
def loyalty(user: User = Depends(current_user), db: Session = Depends(get_db)):
    txs = db.scalars(select(LoyaltyTransaction).where(LoyaltyTransaction.user_id == user.id).order_by(LoyaltyTransaction.id.desc()).limit(50)).all()
    nxt = 1000 if user.loyalty_points < 1000 else 5000 if user.loyalty_points < 5000 else None
    return {"points": user.loyalty_points, "tier": tier(user.loyalty_points), "next_tier_at": nxt,
            "earning_rule": "1 point for every ₹100 on ticketed bookings; 200 points for each successful referral signup.",
            "tiers": [{"name": "Blue", "from": 0}, {"name": "Silver", "from": 1000}, {"name": "Gold", "from": 5000}],
            "transactions": [{"points": t.points, "reason": t.reason, "at": t.created_at.isoformat()} for t in txs]}
