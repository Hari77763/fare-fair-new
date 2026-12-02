"""Buy/wait signal. Falls back to a plain statistical baseline when no trained model exists.
Always returns a confidence and a disclaimer: it is an estimate, never a guarantee."""
from datetime import date
from pathlib import Path

import pandas as pd

from ml.features.build import build

ART = Path(__file__).resolve().parents[1] / "artifacts"


def baseline_signal(current: int, history: list[int]) -> dict:
    if len(history) < 10:
        return {"signal": "unknown", "confidence": "low", "method": "none", "reason": "Not enough price history."}
    pct = sum(1 for p in history if p <= current) / len(history)
    sig = "buy" if pct <= 0.3 else "wait" if pct >= 0.7 else "either"
    return {"signal": sig, "confidence": "medium" if len(history) > 50 else "low", "method": "percentile", "percentile": round(pct * 100)}


def model_signal(route: str, departure: date, today: date, current: int) -> dict:
    import joblib
    bundle = joblib.load(ART / "price_model.joblib")
    row = pd.DataFrame([{"route": route, "departure_date": departure.isoformat(), "observed_at": today.isoformat(), "observed_price": current}])
    X, _, _ = build(row, bundle["route_index"])
    if route not in bundle["route_median"]:
        raise KeyError("unknown route")  # fall back to the statistical baseline
    X["route_median"] = bundle["route_median"][route]
    expected = float(bundle["model"].predict(X)[0])
    ratio = current / expected if expected else 1
    sig = "buy" if ratio <= 0.95 else "wait" if ratio >= 1.08 else "either"
    return {"signal": sig, "confidence": "low", "method": "xgboost", "expected_price": round(expected), "ratio": round(ratio, 3)}


def predict(route: str, departure: date, today: date, current: int, history: list[int]) -> dict:
    try:
        out = model_signal(route, departure, today, current) if (ART / "price_model.joblib").exists() else baseline_signal(current, history)
    except Exception:
        out = baseline_signal(current, history)
    out["disclaimer"] = "Estimate based on past prices. Fares can change at any time; this is not a guarantee."
    return out
