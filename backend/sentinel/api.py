from functools import lru_cache

import pandas as pd
from rest_framework.decorators import api_view
from rest_framework.response import Response
from sqlalchemy import text

from . import copilot, data, drivers

VERDICTS = {"confirmed", "expected", "dismissed"}


def q(sql, **params):
    return pd.read_sql(text(sql), data.ENGINE, params=params)


@lru_cache(maxsize=1)
def transactions():  # restart the server after re-running the pipeline
    return q("SELECT * FROM tx").assign(day=lambda d: pd.to_datetime(d.day))


def reviews_table():
    with data.ENGINE.begin() as c:
        c.execute(text("CREATE TABLE IF NOT EXISTS reviews "
                       "(kpi TEXT, day TEXT, verdict TEXT, note TEXT, PRIMARY KEY (kpi, day))"))


def records(df):
    for col in ("ds", "day"):
        if col in df:
            df[col] = df[col].astype(str).str[:10]
    return df.to_dict("records")


@api_view(["GET"])
def dashboard(request, kpi):
    if kpi not in data.KPIS:
        return Response({"error": "Unknown KPI"}, status=404)
    reviews_table()
    return Response({
        "history": records(q(f"SELECT day, {kpi} AS y FROM kpis ORDER BY day")),
        "forecast": records(q("SELECT ds, lo, mid, hi, model FROM futures WHERE kpi=:k", k=kpi)),
        "anomalies": records(q("SELECT * FROM anomalies WHERE kpi=:k ORDER BY severity DESC", k=kpi)),
        "scores": q("SELECT model, mase, wape, coverage90, selected, calibrated FROM scores WHERE kpi=:k "
                    "ORDER BY mase", k=kpi).to_dict("records"),
        "reviews": q("SELECT day, verdict, note FROM reviews WHERE kpi=:k", k=kpi).to_dict("records"),
    })


@api_view(["GET"])
def explain(request, kpi, day):
    kpis = q("SELECT * FROM kpis", ).assign(day=lambda d: pd.to_datetime(d.day)).set_index("day")
    try:
        ts = pd.Timestamp(day)
        hit = q("SELECT mid FROM anomalies WHERE kpi=:k AND substr(ds,1,10)=:d", k=kpi, d=day)
        base = drivers.baseline_days(kpis, ts)
    except ValueError:
        return Response({"error": "Invalid date"}, status=400)
    if kpi not in data.KPIS or hit.empty or not base:
        return Response({"error": "No explainable anomaly on that date"}, status=404)
    tx = transactions()
    products = drivers.contributions(tx, ts, base, "Description")
    countries = drivers.contributions(tx, ts, base, "Country")
    facts = {"date": day, "kpi": kpi, "actual": round(float(kpis.loc[ts, kpi])),
             "expected": round(float(hit.mid.iloc[0])),
             "top_product": f"{products[0]['name']} ({products[0]['delta']:+.0f} GBP)",
             "top_country": f"{countries[0]['name']} ({countries[0]['delta']:+.0f} GBP)"}
    return Response({"summary": copilot.explain(facts), "products": products, "countries": countries,
                     "baseline": [str(d.date()) for d in base],
                     "model": drivers.shap_drivers(kpis, ts, kpi)})


@api_view(["POST"])
def review(request):
    d = request.data
    if d.get("kpi") not in data.KPIS or d.get("verdict") not in VERDICTS or not d.get("day"):
        return Response({"error": "Need kpi, day and a valid verdict"}, status=400)
    reviews_table()
    with data.ENGINE.begin() as c:
        c.execute(text("INSERT OR REPLACE INTO reviews VALUES (:kpi,:day,:verdict,:note)"),
                  {"kpi": d["kpi"], "day": str(d["day"])[:10], "verdict": d["verdict"],
                   "note": str(d.get("note", ""))[:500]})
    return Response({"ok": True})
