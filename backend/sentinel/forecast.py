"""Rolling-origin forecasts. Every prediction uses only data up to its cutoff."""
import logging

import pandas as pd
from statsforecast import StatsForecast
from statsforecast.models import AutoETS, AutoTheta, SeasonalNaive

FOUNDATION = {"Chronos-2": "amazon/chronos-2", "Chronos-3-tiny": "amazon/chronos-3-tiny"}
_cache = {}


def _pipeline(name):
    if name not in _cache:
        from chronos import BaseChronosPipeline
        _cache[name] = BaseChronosPipeline.from_pretrained(FOUNDATION[name], device_map="cpu")
    return _cache[name]


def _chronos(name, contexts, h):
    out = _pipeline(name).predict_df(
        contexts, prediction_length=h, quantile_levels=[0.05, 0.5, 0.95],
        id_column="unique_id", timestamp_column="ds", target="y")
    return out.rename(columns={"predictions": "mid", "0.05": "lo", "0.95": "hi"})[
        ["unique_id", "ds", "lo", "mid", "hi"]]


def rolling(series: pd.Series, h: int, n: int, only: str | None = None) -> pd.DataFrame:
    """n back-to-back windows of h days, for all models or only one. Long format."""
    df = pd.DataFrame({"unique_id": "kpi", "ds": series.index, "y": series.values})
    sf = StatsForecast(
        models=[SeasonalNaive(7), AutoETS(season_length=7), AutoTheta(season_length=7)], freq="D")
    cv = sf.cross_validation(df=df, h=h, step_size=h, n_windows=n, level=[90])
    frames = []
    for m in ["SeasonalNaive", "AutoETS", "AutoTheta"]:
        f = cv[["ds", "cutoff", "y", m, f"{m}-lo-90", f"{m}-hi-90"]].copy()
        f.columns = ["ds", "cutoff", "y", "mid", "lo", "hi"]
        frames.append(f.assign(model=m))
    base = frames[0][["ds", "cutoff", "y"]]
    contexts = pd.concat([df[df.ds <= c].assign(unique_id=str(c)) for c in base.cutoff.unique()])
    for name in [m for m in FOUNDATION if only in (None, m)]:
        try:
            p = _chronos(name, contexts, h)
        except Exception:  # a missing model must not sink the whole run
            if only:
                raise
            logging.exception("%s skipped", name)
            continue
        p["cutoff"] = pd.to_datetime(p.unique_id)
        frames.append(base.merge(p.drop(columns="unique_id"), on=["ds", "cutoff"]).assign(model=name))
    out = pd.concat(frames, ignore_index=True)
    return out[out.model == only] if only else out


def future(series: pd.Series, model: str, h: int = 14) -> pd.DataFrame:
    df = pd.DataFrame({"unique_id": "kpi", "ds": series.index, "y": series.values})
    if model in FOUNDATION:
        return _chronos(model, df, h)[["ds", "lo", "mid", "hi"]]
    cls = {"SeasonalNaive": SeasonalNaive(7), "AutoETS": AutoETS(season_length=7),
           "AutoTheta": AutoTheta(season_length=7)}[model]
    p = StatsForecast(models=[cls], freq="D").forecast(df=df, h=h, level=[90])
    return p.rename(columns={model: "mid", f"{model}-lo-90": "lo", f"{model}-hi-90": "hi"})[
        ["ds", "lo", "mid", "hi"]]


def score(cv: pd.DataFrame, history: pd.Series) -> pd.DataFrame:
    scale = history.diff(7).abs().mean()
    rows = []
    for m, g in cv.groupby("model"):
        err = (g.y - g.mid).abs()
        rows.append({"model": m, "mase": err.mean() / scale, "wape": err.sum() / g.y.abs().sum(),
                     "coverage90": g.y.between(g.lo, g.hi).mean()})
    return pd.DataFrame(rows).sort_values("mase")
