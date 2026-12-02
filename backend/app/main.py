import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import admin, auth, bookings, catalog, flights, insights, oauth, support, user_features
from app.core.config import get_settings
from app.core.db import Base, SessionLocal, engine
from app.core.security import rate_limit
from app.seed import seed
from app.services.seats import release_expired_holds

settings = get_settings()
log = logging.getLogger("farefair")


async def _housekeeping():
    while True:
        await asyncio.sleep(60)
        try:
            with SessionLocal() as db:
                release_expired_holds(db)
        except Exception:  # never let the loop die
            log.exception("housekeeping failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    import app.models  # noqa: F401  (register tables)

    if settings.environment == "production":  # refuse to start with unsafe defaults
        problems = []
        if settings.jwt_secret.startswith(("change-me", "dev-")) or len(settings.jwt_secret) < 32:
            problems.append("JWT_SECRET must be a random string of at least 32 characters")
        if settings.payment_webhook_secret.startswith(("change-me", "dev-")):
            problems.append("PAYMENT_WEBHOOK_SECRET is still the default")
        if settings.payments_mode == "simulated":
            problems.append("PAYMENTS_MODE=simulated cannot be used in production (no real payment gateway is connected)")
        if settings.dev_return_otp or settings.dev_return_reset_token:
            problems.append("DEV_RETURN_OTP / DEV_RETURN_RESET_TOKEN must be false")
        if problems:
            raise RuntimeError("Unsafe production configuration: " + "; ".join(problems))

    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
    task = asyncio.create_task(_housekeeping())
    yield
    task.cancel()


app = FastAPI(title="FareFair API", version="1.0.0", lifespan=lifespan,
              description="India-first flight metasearch. Two rankings: absolute cheapest and cheapest trusted. No platform fee.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=False, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.url.path.startswith("/api") and not request.url.path.endswith("/stream"):
        try:
            rate_limit(request, settings.rate_limit_per_minute, "global")
        except Exception as exc:
            return JSONResponse({"detail": getattr(exc, "detail", "Too many requests")}, status_code=429)
    response = await call_next(request)
    response.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "strict-origin-when-cross-origin",
                             "Permissions-Policy": "geolocation=(), microphone=(), camera=()"})
    if settings.environment == "production":
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    return response


for r in (auth.router, oauth.router, auth.me_router, catalog.router, flights.router, bookings.router, user_features.router, user_features.groups_router,
          insights.router, support.router, admin.router):
    app.include_router(r, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok", "simulated_suppliers": settings.enable_simulated_suppliers, "payments_mode": settings.payments_mode}
