"""Build a training table of observed prices. Uses real observations from price_history when there are enough;
otherwise a clearly-labelled SYNTHETIC set so the pipeline can be exercised. Never present synthetic output as real insight."""
import sqlite3
import sys
from datetime import date, timedelta

import numpy as np
import pandas as pd


def from_database(db_path: str) -> pd.DataFrame:
    con = sqlite3.connect(db_path)
    df = pd.read_sql("select route, departure_date, observed_price, observed_at, is_simulated from price_history", con)
    con.close()
    return df


def synthetic(n_routes: int = 6, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    routes = ["AMD-DEL", "AMD-BOM", "DEL-BOM", "BOM-GOI", "DEL-DXB", "BOM-SIN"][:n_routes]
    base = {r: rng.integers(250000, 1500000) for r in routes}
    rows = []
    today = date(2026, 1, 1)
    for r in routes:
        for dep_off in range(10, 300, 3):
            dep = today + timedelta(days=dep_off)
            for ahead in (1, 3, 7, 14, 21, 30, 45, 60, 90):
                if ahead > dep_off:
                    continue
                obs = dep - timedelta(days=ahead)
                weekend = 1.12 if dep.weekday() in (4, 6) else 1.0
                season = 1.2 if dep.month in (5, 6, 10, 11, 12) else 1.0
                urgency = 1 + max(0, 21 - ahead) * 0.018
                price = base[r] * weekend * season * urgency * rng.normal(1, 0.06)
                rows.append((r, dep.isoformat(), int(price), obs.isoformat(), True))
    return pd.DataFrame(rows, columns=["route", "departure_date", "observed_price", "observed_at", "is_simulated"])


def load(db_path: str | None = None, min_real: int = 500) -> tuple[pd.DataFrame, str]:
    if db_path:
        try:
            df = from_database(db_path)
            real = df[~df.is_simulated.astype(bool)]
            if len(real) >= min_real:
                return real, "real"
        except Exception:
            pass
    return synthetic(), "synthetic"


if __name__ == "__main__":
    df, kind = load(sys.argv[1] if len(sys.argv) > 1 else None)
    print(kind, len(df))
