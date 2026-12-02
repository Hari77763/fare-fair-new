"""Price breakdown, display formatting and fare-equivalence warnings.

P_total = P_base + P_tax + P_mandatory_fees.  Optional services are never part of the total."""
from app.models import FareProduct, SupplierOffer


def breakdown(offer: SupplierOffer) -> dict:
    return {
        "base_fare": offer.base_fare,
        "taxes": offer.taxes,
        "supplier_fee": offer.supplier_fee,
        "payment_fee": offer.payment_fee,
        "other_mandatory_fees": offer.other_mandatory_fees,
        "total": offer.total_price,
        "currency": offer.currency,
        "farefair_fee": 0,
    }


def total_of(base: int, taxes: int, supplier_fee: int = 0, payment_fee: int = 0, other: int = 0) -> int:
    return base + taxes + supplier_fee + payment_fee + other


def format_money(minor: int, currency: str = "INR") -> str:
    symbol = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£", "AED": "AED "}.get(currency, currency + " ")
    return f"{symbol}{minor / 100:,.0f}"


def offer_warnings(fp: FareProduct, siblings: list[FareProduct]) -> list[str]:
    """Fare equivalence rules: warn when a cheaper ticket is a less useful fare than another one on the
    same journey. Deterministic rules, so every warning can be explained."""
    out: list[str] = []
    if fp.fare_family == "Details on seller's site":
        return ["Price from a recent fare index and may have changed. Baggage, refund and change rules are shown by the seller."]
    best_bag = max((s.checked_bag_kg for s in siblings), default=0)
    if fp.checked_bag_kg == 0:
        out.append("No checked baggage included" + (f" (other fares include {best_bag} kg)" if best_bag else ""))
    elif fp.checked_bag_kg < best_bag:
        out.append(f"{fp.checked_bag_kg} kg checked baggage (other fares include {best_bag} kg)")
    if not fp.refundable and any(s.refundable for s in siblings):
        out.append("Non-refundable (a refundable fare is available for this flight)")
    if fp.change_fee_minor is None:
        out.append("Date changes are not permitted")
    return out
