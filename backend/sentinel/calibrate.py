"""Rolling conformal ranges: each range is sized from errors already observed before it."""
import pandas as pd


def calibrate(w: pd.DataFrame, gap: int = 7) -> pd.DataFrame:
    w = w[w.y > 0].sort_values("ds").copy()  # closed days are not anomalies
    q = (w.y - w.mid).abs().shift(gap).rolling(180, min_periods=60).quantile(0.9)
    w["lo"], w["hi"] = w.mid - q, w.mid + q
    w["severity"] = (w.y - w.mid).abs() / q.clip(lower=1e-9)
    return w[q.notna()]
