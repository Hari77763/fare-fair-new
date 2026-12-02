"""Price verification. A fare is only 'verified' when the supplier confirmed it recently.
Data that merely came from an API, or from the cache, is never labelled verified."""
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.timeutil import ensure_utc, now
from app.models import PriceVerificationEvent, SupplierOffer
from app.suppliers.registry import get_adapters


def effective_status(offer: SupplierOffer) -> str:
    if offer.verification_status == "unavailable":
        return "unavailable"
    verified_at = ensure_utc(offer.last_verified_at)
    window = timedelta(seconds=get_settings().verified_window_seconds)
    if verified_at and now() - verified_at <= window:
        return "verified"
    return "needs_refresh"


async def verify_offer(db: Session, offer: SupplierOffer) -> dict:
    """Revalidate with the supplier where supported. Returns the latest confirmed state."""
    adapter = get_adapters().get(offer.supplier.key)
    old_total = offer.total_price
    if not adapter or not offer.supplier_ref:
        return {"status": "needs_refresh", "changed": False, "message": "This supplier cannot be revalidated."}
    try:
        result = await adapter.verify_price(offer.supplier_ref, old_total)
    except Exception:  # supplier error: keep the old price but do not claim it is verified
        return {"status": "needs_refresh", "changed": False, "message": "The supplier could not be reached."}

    if result.status == "unavailable":
        offer.verification_status = "unavailable"
    elif result.status == "verified" and result.total_price is not None:
        if result.total_price != old_total:
            scale = result.total_price / old_total
            offer.base_fare = result.base_fare if result.base_fare is not None else round(offer.base_fare * scale)
            offer.taxes = result.taxes if result.taxes is not None else round(offer.taxes * scale)
            offer.supplier_fee = round(offer.supplier_fee * scale)
            offer.total_price = result.total_price
            # keep the stored components consistent with the confirmed total
            drift = offer.total_price - (offer.base_fare + offer.taxes + offer.supplier_fee + offer.payment_fee + offer.other_mandatory_fees)
            offer.taxes += drift
        offer.verification_status = "verified"
        offer.last_verified_at = now()
        offer.last_checked_at = now()
    db.add(PriceVerificationEvent(offer_id=offer.id, old_total=old_total, new_total=result.total_price, status=result.status))
    db.commit()
    if result.status == "unavailable" or (result.status == "verified" and result.total_price != old_total):
        # the cached search results for this supplier are now known to be stale: drop them so the next search cannot re-show the old price
        from app.core.cache import cache_delete_prefix

        cache_delete_prefix(f"search:{offer.supplier.key}:")
    return {
        "status": effective_status(offer),
        "changed": result.status == "verified" and result.total_price != old_total,
        "old_total": old_total,
        "total": offer.total_price,
        "message": result.message,
    }
