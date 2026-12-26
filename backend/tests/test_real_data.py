"""Invariants checked on the real UCI file (downloaded once, then cached)."""
import pandas as pd
import pytest

from sentinel import data, drivers
from sentinel.calibrate import calibrate


@pytest.fixture(scope="module")
def loaded():
    tx = data.clean(data.raw())
    return tx, data.daily(tx)


def test_daily_revenue_reconciles(loaded):
    tx, kpis = loaded
    assert kpis.revenue.sum() == pytest.approx(tx.amount.sum())


def test_contributions_add_up_and_baseline_is_past(loaded):
    tx, kpis = loaded
    day = kpis[kpis.orders > 0].index[-1]
    base = drivers.baseline_days(kpis, day)
    assert max(base) < day
    parts = drivers.contributions(tx, day, base, "Country")
    expected = kpis.revenue[day] - kpis.revenue[base].mean()
    assert sum(p["delta"] for p in parts) == pytest.approx(expected)


def test_calibration_never_uses_the_future(loaded):
    _, kpis = loaded
    w = pd.DataFrame({"ds": kpis.index, "y": kpis.revenue, "mid": kpis.revenue.shift(7)}).dropna()
    full, past = calibrate(w), calibrate(w.iloc[:400])
    pd.testing.assert_frame_equal(full.loc[past.index], past)
