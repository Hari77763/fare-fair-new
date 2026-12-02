from sklearn.ensemble import IsolationForest
from xgboost import XGBRegressor


def price_model() -> XGBRegressor:
    return XGBRegressor(n_estimators=250, max_depth=5, learning_rate=0.06, subsample=0.9, objective="reg:squarederror", random_state=7)


def anomaly_model() -> IsolationForest:
    return IsolationForest(n_estimators=200, contamination=0.02, random_state=7)
