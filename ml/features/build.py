import pandas as pd

FEATURES = ["days_ahead", "dow", "month", "weekend", "route_code", "route_median"]


def build(df: pd.DataFrame, route_index: dict[str, int] | None = None):
    d = df.copy()
    d["dep"] = pd.to_datetime(d["departure_date"])
    d["obs"] = pd.to_datetime(d["observed_at"].astype(str).str[:10])
    d["days_ahead"] = (d["dep"] - d["obs"]).dt.days.clip(lower=0)
    d["dow"] = d["dep"].dt.dayofweek
    d["month"] = d["dep"].dt.month
    d["weekend"] = d["dow"].isin([4, 6]).astype(int)
    route_index = route_index or {r: i for i, r in enumerate(sorted(d["route"].unique()))}
    d["route_code"] = d["route"].map(route_index).fillna(-1).astype(int)
    d["route_median"] = d.groupby("route")["observed_price"].transform("median")
    return d[FEATURES], d["observed_price"], route_index
