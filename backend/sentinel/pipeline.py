"""Run once: python -m sentinel.pipeline"""
import holidays
import pandas as pd

from . import data, forecast
from .calibrate import calibrate

H, WINDOWS, HOLDOUT = 14, 12, 4


def main():
    tx = data.clean(data.raw())
    kpis = data.daily(tx)
    tx[["day", "Country", "Description", "amount"]].to_sql("tx", data.ENGINE, if_exists="replace", index=False)
    kpis.reset_index().to_sql("kpis", data.ENGINE, if_exists="replace", index=False)
    uk = holidays.country_holidays("GB", subdiv="ENG")
    scores, anomalies, futures = [], [], []
    for kpi in data.KPIS:
        s = kpis[kpi]
        cv = forecast.rolling(s, H, WINDOWS)
        cuts = sorted(cv.cutoff.unique())
        select = cv[cv.cutoff < cuts[-HOLDOUT]]
        hold = cv[cv.cutoff >= cuts[-HOLDOUT]]
        train = s[s.index <= cuts[0]]
        best = forecast.score(select, train).model.iloc[0]  # chosen before seeing the holdout
        weekly = forecast.rolling(s, 7, (len(s) - 120) // 7, only=best)
        w = calibrate(weekly)
        covered = w.y.between(w.lo, w.hi)
        table = forecast.score(hold, train).assign(kpi=kpi, selected=lambda d: d.model == best)
        table["calibrated"] = table.selected.map({True: covered.mean(), False: None})
        scores.append(table)
        w = w[~covered].assign(kpi=kpi, holiday=lambda d: [uk.get(x, "") for x in d.ds])
        anomalies.append(w[["kpi", "ds", "y", "lo", "mid", "hi", "severity", "model", "holiday"]])
        futures.append(forecast.future(s, best).assign(kpi=kpi, model=best))
    for name, frames in [("scores", scores), ("anomalies", anomalies), ("futures", futures)]:
        pd.concat(frames).to_sql(name, data.ENGINE, if_exists="replace", index=False)
    print(pd.concat(scores).to_string(index=False))


if __name__ == "__main__":
    main()
