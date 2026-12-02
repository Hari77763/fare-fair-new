"""Idempotent seed: reference data, suppliers, coupons, banners and (development only) demo accounts."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import reference as ref
from app.core.config import get_settings
from app.core.security import hash_password, random_token
from app.models import Airline, Airport, Banner, Coupon, Supplier, SupplierTerms, User
from app.suppliers.registry import get_adapters

# Trust factors (0..1). Simulated values for demos; real values must come from measured data.
TRUST_SEED = {
    "sim_airline_direct": ({"price_accuracy": 0.97, "completion": 0.96, "complaints": 0.94, "refund_support": 0.9, "identity": 1.0}, 800),
    "sim_ota_one": ({"price_accuracy": 0.9, "completion": 0.88, "complaints": 0.85, "refund_support": 0.8, "identity": 0.95}, 400),
    "sim_ota_two": ({"price_accuracy": 0.6, "completion": 0.8, "complaints": 0.7, "refund_support": 0.6, "identity": 0.8}, 20),
    "sim_consolidator": ({"price_accuracy": 0.8, "completion": 0.7, "complaints": 0.7, "refund_support": 0.6, "identity": 0.8}, 120),
    "sim_flaky": ({"price_accuracy": 0.5, "completion": 0.6, "complaints": 0.6, "refund_support": 0.5, "identity": 0.7}, 8),
    "amadeus": ({"price_accuracy": 0.0, "completion": 0.0, "complaints": 0.0, "refund_support": 0.0, "identity": 1.0}, 0),
}


def seed(db: Session) -> None:
    for code, a in ref.airports().items():
        if not db.get(Airport, code):
            db.add(Airport(iata=code, name=a["name"], city=a["city"], city_code=a["city_code"], country=a["country"],
                           country_name=a["country_name"], timezone=a["timezone"], lat=a["lat"], lon=a["lon"],
                           tags=a["tags"], nearby=a["nearby"]))
    for code, a in ref.airlines().items():
        if not db.get(Airline, code):
            db.add(Airline(code=code, name=a["name"], country=a["country"]))
    db.flush()

    for key, adapter in get_adapters().items():
        s = db.scalar(select(Supplier).where(Supplier.key == key))
        factors, evidence = TRUST_SEED.get(key, ({}, 0))
        if not s:
            s = Supplier(key=key, name=adapter.name, supplier_type=adapter.supplier_type, enabled=True,
                         is_simulated=adapter.is_simulated, capabilities=adapter.get_capabilities(),
                         trust_factors=factors, evidence_count=evidence, cache_ttl_seconds=adapter.cache_ttl_seconds)
            db.add(s)
            db.flush()
        else:
            s.capabilities = adapter.get_capabilities()
        if not db.scalar(select(SupplierTerms).where(SupplierTerms.supplier_id == s.id)):
            t = adapter.get_terms()
            db.add(SupplierTerms(supplier_id=s.id, may_display_alongside_competitors=t["may_display_alongside_competitors"],
                                 may_cache=t["may_cache"], max_cache_seconds=t["max_cache_seconds"],
                                 may_store_raw_response=t["may_store_raw_response"], may_redistribute=t["may_redistribute"],
                                 notes="Simulated supplier for development" if adapter.is_simulated else None))

    coupons = [
        Coupon(code="WELCOME5", description="5% off your first booking (max ₹500)", kind="percent", value=5, max_discount=50000,
               min_spend=200000, first_booking_only=True),
        Coupon(code="FLY500", description="₹500 off bookings above ₹6,000", kind="flat", value=50000, min_spend=600000, per_user_limit=3),
        Coupon(code="STUDENT10", description="10% off for students (max ₹800)", kind="percent", value=10, max_discount=80000,
               min_spend=300000, student_only=True, per_user_limit=5),
        Coupon(code="AMDDEL150", description="₹150 off Ahmedabad and Delhi flights", kind="flat", value=15000, min_spend=300000,
               routes=["AMD-DEL", "DEL-AMD"], per_user_limit=5),
    ]
    for c in coupons:
        if not db.scalar(select(Coupon).where(Coupon.code == c.code)):
            db.add(c)

    if not db.scalar(select(Banner.id)):
        db.add_all([
            Banner(title="Winter getaways", body="Compare fares to Goa, Kochi and Dubai for December.", link="/explore", kind="seasonal"),
            Banner(title="Set a price alert", body="Tell us your target total and we will watch the fare.", link="/price-alerts", kind="promo"),
            Banner(title="Honest totals", body="Every price includes mandatory taxes and fees. FareFair adds no fee.", link="/how-it-works", kind="notice"),
        ])

    settings = get_settings()
    if settings.environment == "development":
        demo = [("admin@example.com", "Admin#12345", "Demo Admin", "admin"), ("support@example.com", "Support#12345", "Demo Support", "support"),
                ("demo@example.com", "Demo#12345", "Demo Traveller", "customer")]
        for email, pw, name, role in demo:
            if not db.scalar(select(User).where(User.email == email)):
                db.add(User(email=email, password_hash=hash_password(pw), name=name, role=role,
                            referral_code=random_token(6)[:8].upper(), is_student=(role == "customer")))
    if not get_settings().enable_simulated_suppliers:  # demo suppliers are switched off: keep their rows disabled too
        for row in db.scalars(select(Supplier).where(Supplier.is_simulated.is_(True))):
            row.enabled = False
    db.commit()
