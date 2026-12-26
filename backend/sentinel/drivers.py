"""Why did the KPI move? Exact accounting first, model-based SHAP second."""
import pandas as pd
import shap
from xgboost import XGBRegressor


def baseline_days(kpis: pd.DataFrame, day: pd.Timestamp) -> list:
    """Up to four previous trading days with the same weekday."""
    prior = kpis[(kpis.index < day) & (kpis.index.day_of_week == day.day_of_week) & (kpis.orders > 0)]
    return list(prior.index[-4:])


def contributions(tx: pd.DataFrame, day, base: list, by: str, top: int = 6) -> list:
    """Net revenue change split by segment. Parts add up exactly to the total change."""
    now = tx[tx.day == day].groupby(by).amount.sum()
    before = tx[tx.day.isin(base)].groupby(by).amount.sum() / len(base)
    delta = now.sub(before, fill_value=0)
    delta = delta.reindex(delta.abs().sort_values(ascending=False).index)
    rows = [{"name": str(k), "delta": float(v)} for k, v in delta.head(top).items()]
    return rows + [{"name": "All others", "delta": float(delta.iloc[top:].sum())}]


def shap_drivers(kpis: pd.DataFrame, day, kpi: str) -> dict:
    x = kpis[["orders", "customers", "new_customers", "units_per_order",
              "unit_price", "return_rate", "non_uk_share"]].drop(columns=[kpi], errors="ignore")
    x = x.assign(weekday=kpis.index.day_of_week, month=kpis.index.month)
    past = (kpis.index < day) & (kpis.orders > 0)
    model = XGBRegressor(n_estimators=200, max_depth=3, learning_rate=0.04, random_state=0)
    model.fit(x[past], kpis.loc[past, kpi])
    row = x.loc[[day]]
    values = shap.TreeExplainer(model).shap_values(row)[0]
    items = sorted(zip(x.columns, row.iloc[0], values), key=lambda t: -abs(t[2]))[:6]
    return {"predicted": float(model.predict(row)[0]), "actual": float(kpis.loc[day, kpi]),
            "factors": [{"name": n, "value": float(v), "effect": float(e)} for n, v, e in items]}
