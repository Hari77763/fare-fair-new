"""python -m ml.training.train [path/to/farefair.db]   -> ml/artifacts/*.joblib + metrics.json"""
import json
import sys
from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import train_test_split

from ml.data_pipeline.export import load
from ml.features.build import build
from ml.models.definitions import anomaly_model, price_model

OUT = Path(__file__).resolve().parents[1] / "artifacts"


def main(db: str | None = None) -> dict:
    df, kind = load(db)
    X, y, idx = build(df)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=7)
    model = price_model().fit(Xtr, ytr)
    mae = float(mean_absolute_error(yte, model.predict(Xte)))
    baseline = float(mean_absolute_error(yte, np.full(len(yte), ytr.median())))
    resid = (y - model.predict(X)).to_numpy().reshape(-1, 1)
    anomaly = anomaly_model().fit(resid)
    OUT.mkdir(exist_ok=True)
    medians = df.groupby("route")["observed_price"].median().to_dict()
    joblib.dump({"model": model, "route_index": idx, "route_median": medians}, OUT / "price_model.joblib")
    joblib.dump(anomaly, OUT / "anomaly.joblib")
    metrics = {"data": kind, "rows": int(len(df)), "mae_minor_units": round(mae), "baseline_mae": round(baseline),
               "note": "Trained on SYNTHETIC data. Do not present as real predictions." if kind == "synthetic" else "Trained on real observations."}
    (OUT / "metrics.json").write_text(json.dumps(metrics, indent=2))
    return metrics


if __name__ == "__main__":
    print(main(sys.argv[1] if len(sys.argv) > 1 else None))
