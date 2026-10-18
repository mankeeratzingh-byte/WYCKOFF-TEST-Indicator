import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
from wyckoff_engine import analyze, normalize, point_figure_columns, Settings
from daily_scan import read_symbols, split_batch


def fake_data(n=250):
    idx = pd.bdate_range("2025-01-01", periods=n)
    x = np.linspace(200, 155, 105)
    flat = 155 + 4 * np.sin(np.arange(n - 105) / 8)
    price = np.r_[x, flat]
    return pd.DataFrame({
        "Open": price - 0.4, "High": price + 1.8,
        "Low": price - 1.8, "Close": price,
        "Volume": np.full(n, 1_000_000, dtype=float)
    }, index=idx)


def test_classification_has_all_nine_tests_each_side():
    df = fake_data()
    benchmark = fake_data().assign(Close=lambda z: np.full(len(z), 150))
    res = analyze("TEST", df, benchmark)
    assert res is not None
    assert res["Close"] > 0
    assert len(res["Buy tests detail"].split(" | ")) == 9
    assert "Unverified" in res["Buy tests detail"]
    assert res["P&F columns"] >= 0
    assert res["As of"] == str(df.index[-1].date())


def test_missing_data_not_scored():
    assert analyze("TEST", fake_data().iloc[:10], None) is None
    assert normalize(pd.DataFrame()).empty


def test_pnf_change_columns_after_reversal():
    p = pd.Series([100, 101, 102, 103, 104, 101, 99, 96, 100])
    columns = point_figure_columns(p, box=1, reversal=3)
    assert len(columns) >= 2
    assert columns[0][0] == "X"
    assert columns[1][0] == "O"


def test_membership_csv_parsing():
    assert read_symbols("Company Name,Symbol,Industry\nA,RELIANCE,Oil\nB,INFY,IT\nA,RELIANCE,Oil\n") == ["RELIANCE", "INFY"]


def test_yahoo_batch_column_orders():
    d = fake_data().iloc[:5]
    for group in ("ticker", "column"):
        multi = pd.concat({"AAA.NS": d}, axis=1) if group == "ticker" else pd.concat({"AAA.NS": d}, axis=1).swaplevel(axis=1)
        assert "AAA.NS" in split_batch(multi, ["AAA.NS"])
