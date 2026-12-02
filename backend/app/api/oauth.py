"""Social sign-in (Google, Microsoft, X) with the authorization-code flow + PKCE.
Each provider is enabled only when its client id/secret are set. Apple is not enabled yet (needs an Apple Developer account).
Security: state is single-use and server-held; PKCE verifier never leaves the server; tokens are returned in the URL fragment;
existing accounts are linked automatically only when the provider asserts a verified email (Google). Otherwise the user must
sign in with their existing method first (prevents account takeover through unverified provider emails)."""
import base64
import hashlib
import logging
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.auth import session
from app.core.cache import cache_get, cache_set
from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import random_token, rate_limit
from app.models import OAuthIdentity, User
from app.services.notify import audit

router = APIRouter(prefix="/auth", tags=["oauth"])
settings = get_settings()
log = logging.getLogger("farefair.oauth")


def _providers() -> dict[str, dict]:
    ms = f"https://login.microsoftonline.com/{settings.microsoft_tenant}/oauth2/v2.0"
    return {
        "google": {"id": settings.google_client_id, "secret": settings.google_client_secret, "pkce": True,
                   "auth": "https://accounts.google.com/o/oauth2/v2/auth", "token": "https://oauth2.googleapis.com/token",
                   "userinfo": "https://openidconnect.googleapis.com/v1/userinfo", "scope": "openid email profile", "extra": {"prompt": "select_account"}},
        "microsoft": {"id": settings.microsoft_client_id, "secret": settings.microsoft_client_secret, "pkce": True,
                      "auth": f"{ms}/authorize", "token": f"{ms}/token", "userinfo": "https://graph.microsoft.com/oidc/userinfo",
                      "scope": "openid email profile", "extra": {"prompt": "select_account"}},
        "x": {"id": settings.x_client_id, "secret": settings.x_client_secret, "pkce": True,
              "auth": "https://twitter.com/i/oauth2/authorize", "token": "https://api.twitter.com/2/oauth2/token",
              "userinfo": "https://api.twitter.com/2/users/me?user.fields=name,username,confirmed_email", "scope": "users.read tweet.read users.email", "extra": {}},
    }


def _callback(provider: str) -> str:
    return f"{settings.public_url.rstrip('/')}/api/auth/oauth/{provider}/callback"


@router.get("/providers")
def providers():
    p = _providers()
    return {"email": True, "google": bool(p["google"]["id"] and p["google"]["secret"]),
            "microsoft": bool(p["microsoft"]["id"] and p["microsoft"]["secret"]),
            "x": bool(p["x"]["id"] and p["x"]["secret"]), "apple": False}


def _fail(msg: str) -> RedirectResponse:
    return RedirectResponse(f"{settings.public_url.rstrip('/')}/login?" + urlencode({"error": msg}), status_code=302)


@router.get("/oauth/{provider}/start")
def start(provider: str, request: Request, mode: str = "login"):
    rate_limit(request, 30, "oauth")
    cfg = _providers().get(provider)
    if not cfg:
        raise HTTPException(404, "Unknown provider")
    if not (cfg["id"] and cfg["secret"]):
        return _fail(f"{provider.capitalize()} sign-in is not set up yet")
    state, verifier = random_token(24), random_token(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    cache_set(f"oauth:{state}", {"provider": provider, "verifier": verifier}, 600)
    q = {"response_type": "code", "client_id": cfg["id"], "redirect_uri": _callback(provider), "scope": cfg["scope"], "state": state,
         "code_challenge": challenge, "code_challenge_method": "S256", **cfg["extra"]}
    return RedirectResponse(f"{cfg['auth']}?{urlencode(q)}", status_code=302)


async def _profile(provider: str, cfg: dict, code: str, verifier: str) -> dict:
    data = {"grant_type": "authorization_code", "code": code, "redirect_uri": _callback(provider), "client_id": cfg["id"], "code_verifier": verifier}
    auth = (cfg["id"], cfg["secret"]) if provider == "x" else None  # X uses HTTP basic for confidential clients
    if provider != "x":
        data["client_secret"] = cfg["secret"]
    async with httpx.AsyncClient(timeout=10) as c:
        t = await c.post(cfg["token"], data=data, auth=auth, headers={"accept": "application/json"})
        if t.status_code != 200:
            raise ValueError("token exchange failed")
        access = t.json()["access_token"]
        u = await c.get(cfg["userinfo"], headers={"authorization": f"Bearer {access}"})
        if u.status_code != 200:
            raise ValueError("profile fetch failed")
        j = u.json()
    if provider == "x":
        d = j.get("data", {})
        email = d.get("confirmed_email")
        return {"sub": d["id"], "email": email, "verified": bool(email), "name": d.get("name") or d.get("username") or "Traveller"}
    email = j.get("email")
    verified = bool(j.get("email_verified")) if provider == "google" else False  # Microsoft emails are not guaranteed verified
    return {"sub": j["sub"], "email": email, "verified": verified, "name": j.get("name") or (email or "Traveller").split("@")[0]}


@router.get("/oauth/{provider}/callback")
async def callback(provider: str, request: Request, code: str | None = None, state: str | None = None, error: str | None = None,
                   db: Session = Depends(get_db)):
    rate_limit(request, 30, "oauth")
    cfg = _providers().get(provider)
    if error or not code or not state or not cfg:
        return _fail("Sign-in was cancelled")
    saved = cache_get(f"oauth:{state}")
    cache_set(f"oauth:{state}", None, 1)  # best-effort single use
    if not saved or saved.get("provider") != provider:
        return _fail("That sign-in link expired. Please try again")
    try:
        prof = await _profile(provider, cfg, code, saved["verifier"])
    except Exception:
        log.exception("oauth profile failed for %s", provider)
        return _fail(f"Could not complete {provider.capitalize()} sign-in")
    ident = db.scalar(select(OAuthIdentity).where(OAuthIdentity.provider == provider, OAuthIdentity.subject == prof["sub"]))
    user = db.get(User, ident.user_id) if ident else None
    if not user:
        email = (prof["email"] or f"{provider}-{prof['sub']}@users.noemail.farefair").lower()
        existing = db.scalar(select(User).where(func.lower(User.email) == email))
        if existing and not prof["verified"]:
            return _fail("An account with this email already exists. Sign in with your password or Google first.")
        user = existing or User(email=email, name=prof["name"][:120], referral_code=random_token(6)[:8].upper())
        if not existing:
            db.add(user)
            db.flush()
        db.add(OAuthIdentity(user_id=user.id, provider=provider, subject=prof["sub"]))
        audit(db, user, f"auth.oauth_link.{provider}", "user", user.id)
    if not user.is_active:
        return _fail("This account is disabled")
    db.commit()
    token = session(user)["token"]
    return RedirectResponse(f"{settings.public_url.rstrip('/')}/auth/callback#token={token}", status_code=302)
