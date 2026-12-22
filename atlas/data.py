"""Read a consistent business dataset. Build the shared sample from BloomLedger."""

from pathlib import Path
from io import BytesIO
import sqlite3
import warnings
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DAILY = "date sku channel units revenue cost ad_spend".split()
CATALOG = "sku product category stock lead_days".split()


def read(raw, columns):
    if isinstance(raw, bytes):
        raw = BytesIO(raw)
    with warnings.catch_warnings():
        warnings.simplefilter("error", pd.errors.ParserWarning)
        try:
            df = pd.read_csv(
                raw,
                dtype=str,
                encoding="utf-8-sig",
                keep_default_na=False,
                index_col=False,
            )
        except pd.errors.ParserWarning as err:
            raise ValueError("CSV header and data width differ.") from err
    if list(df.columns) != columns or len(df) == 0:
        raise ValueError("Expected populated CSV with columns " + ", ".join(columns))
    if len(df) > 150000:
        raise ValueError("Maximum 150,000 input rows.")
    for k in columns:
        df[k] = df[k].str.strip()
        if (df[k] == "").any() or df[k].str.len().max() > 100:
            raise ValueError(f"Blank or overlong field in {k}.")
    for k in set(columns) & {
        "units",
        "stock",
        "lead_days",
        "revenue",
        "cost",
        "ad_spend",
    }:
        if not df[k].str.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?").all():
            raise ValueError(
                f"Invalid {k}. Use nonnegative numbers and up to two decimals."
            )
        v = pd.to_numeric(df[k], errors="coerce")
        if not np.isfinite(v).all() or (v > 1e10).any():
            raise ValueError(f"Out of range {k}.")
        if k in ("stock", "units", "lead_days"):
            if (v % 1 != 0).any() or (v > 1000000).any():
                raise ValueError(f"Check whole numbers in {k}.")
            v = v.astype(int)
        df[k] = v
    return df


def load(daily=DATA / "daily.csv", catalog=DATA / "catalog.csv"):
    d = read(daily, DAILY)
    c = read(catalog, CATALOG)
    if not d.date.str.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}").all():
        raise ValueError("Use YYYY-MM-DD dates in 2000–2099.")
    dates = pd.to_datetime(d.date, format="%Y-%m-%d", errors="coerce")
    if dates.isna().any() or (dates.max() - dates.min()).days > 1825:
        raise ValueError("Provide valid dates within 1,826 calendar days.")
    if d.duplicated(["date", "sku", "channel"]).any() or c.sku.duplicated().any():
        raise ValueError("Duplicate daily key or duplicate catalog SKU.")
    if not c.lead_days.between(1, 90).all():
        raise ValueError("Lead days must be between 1 and 90.")
    if set(c.sku) != set(d.sku):
        raise ValueError("Every SKU must occur in both files.")
    if len(c) > 250 or d.channel.nunique() > 30:
        raise ValueError("Limit input to 250 products and 30 channels.")
    return d.sort_values(DAILY[:3]).reset_index(drop=True), c.reset_index(drop=True)


def demo():
    """Split ad cost once by order counts with largest remainder rounding."""
    db = ROOT / ".local" / "bloom.sqlite"
    if not db.exists():
        raise SystemExit("Run python build.py first")
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as con:
        d = pd.read_sql_query(
            """SELECT day AS date,CAST(sku AS TEXT) AS sku,channel,SUM(qty) AS units,
                       SUM(revenue) AS revenue,SUM(cogs+fee+freight) AS cost,COUNT(*) AS n
                       FROM sales GROUP BY day,sku,channel ORDER BY day,sku,channel""",
            con,
        )
        a = pd.read_sql_query(
            "SELECT day AS date,channel,SUM(spend) AS spend FROM ads GROUP BY day,channel",
            con,
        )
    con.close()
    key = ["date", "channel"]
    d = d.merge(a, on=key, how="left", validate="many_to_one")
    shares = d.spend * d.n / d.groupby(key).n.transform("sum")
    d["ad_spend"] = np.floor(shares).astype(int)
    d["fraction"] = shares - d.ad_spend
    left = d.spend - d.groupby(key).ad_spend.transform("sum")
    d.ad_spend += (
        d.groupby(key).fraction.rank(ascending=False, method="first") <= left
    ).astype(int)
    if d.ad_spend.sum() != a.spend.sum():
        raise ValueError("Ad spend was lost or duplicated")
    c = pd.read_csv(ROOT / "reports" / "inventory.csv").rename(
        columns={"lead": "lead_days"}
    )
    DATA.mkdir(exist_ok=True)
    for name, df in (("daily", d[DAILY]), ("catalog", c[CATALOG])):
        df.to_csv(DATA / (name + ".csv"), index=False, lineterminator="\n")
    df, cat = load()
    print(
        f"{len(df):,} daily keys, {len(cat)} products, net contribution {(df.revenue - df.cost - df.ad_spend).sum():,.0f}"
    )


if __name__ == "__main__":
    demo()
