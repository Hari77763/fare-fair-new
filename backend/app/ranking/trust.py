"""Provider reliability scoring. Weights are initial design assumptions, not a validated model.

Trust is never inferred from popularity or from commission paid. A supplier with too little evidence is
labelled "Not yet rated" and is excluded from the cheapest-trusted ranking."""
from app.models import Supplier

WEIGHTS = {
    "price_accuracy": 0.30,   # historical price accuracy
    "completion": 0.25,       # successful booking / referral completion
    "complaints": 0.20,       # complaints and dispute rate (1 = none)
    "refund_support": 0.15,   # refund and support performance
    "identity": 0.10,         # supplier identity and authorisation checks
}
MIN_EVIDENCE = 50       # observations required before a supplier is rated
TRUST_THRESHOLD = 0.75  # minimum score for the cheapest-trusted ranking


def trust_score(factors: dict) -> float:
    return round(sum(WEIGHTS[k] * float(factors.get(k, 0.0)) for k in WEIGHTS), 3)


def trust_state(supplier: Supplier) -> dict:
    score = trust_score(supplier.trust_factors or {})
    rated = (supplier.evidence_count or 0) >= MIN_EVIDENCE
    if not rated:
        label, trusted = "Not yet rated", False
    elif score >= TRUST_THRESHOLD:
        label, trusted = "Trusted seller", True
    else:
        label, trusted = "Below trust threshold", False
    return {"score": score if rated else None, "rated": rated, "trusted": trusted, "label": label}
