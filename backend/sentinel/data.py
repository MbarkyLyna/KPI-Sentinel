"""Download, clean and aggregate UCI Online Retail II into daily KPIs."""
import io
import zipfile
from pathlib import Path

import pandas as pd
import requests
from sqlalchemy import create_engine

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
ENGINE = create_engine(f"sqlite:///{DATA / 'sentinel.db'}")
KPIS = ["revenue", "orders", "customers"]


def raw() -> pd.DataFrame:
    DATA.mkdir(exist_ok=True)
    xlsx = DATA / "online_retail_II.xlsx"
    if not xlsx.exists():
        r = requests.get(URL, timeout=600)
        r.raise_for_status()
        zipfile.ZipFile(io.BytesIO(r.content)).extractall(DATA)
    sheets = pd.read_excel(xlsx, sheet_name=None, dtype={"Invoice": str, "StockCode": str})
    return pd.concat(sheets.values(), ignore_index=True)


def clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.drop_duplicates()  # the two yearly sheets overlap
    df = df[df.StockCode.str.match(r"^\d{5}") & (df.Price > 0)].copy()  # products only
    df["day"] = df.InvoiceDate.dt.normalize()
    df["amount"] = df.Quantity * df.Price  # returns are negative: net revenue
    df["sale"] = ~df.Invoice.str.startswith("C") & (df.Quantity > 0)
    return df


def daily(tx: pd.DataFrame) -> pd.DataFrame:
    s = tx[tx.sale]
    first = s.dropna(subset=["Customer ID"]).groupby("Customer ID").day.min()
    g = s.groupby("day")
    out = pd.DataFrame({
        "revenue": tx.groupby("day").amount.sum(),
        "orders": g.Invoice.nunique(),
        "customers": g["Customer ID"].nunique(),
        "units_per_order": g.Quantity.sum() / g.Invoice.nunique(),
        "unit_price": g.amount.sum() / g.Quantity.sum(),
        "return_rate": -tx[~tx.sale].groupby("day").amount.sum() / g.amount.sum(),
        "non_uk_share": s[s.Country != "United Kingdom"].groupby("day").amount.sum() / g.amount.sum(),
        "new_customers": first.value_counts(),
    })
    return out.asfreq("D").fillna(0).rename_axis("day")
