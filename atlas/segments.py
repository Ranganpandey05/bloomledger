"""Group simulated Web buyers using only information available before May."""

from contextlib import closing
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits


ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = pd.Timestamp("2026-05-01")
DATA_END = pd.Timestamp("2026-06-30")
SETTLEMENT = pd.Timedelta(days=7)
HISTORY_START = SNAPSHOT - SETTLEMENT - pd.Timedelta(days=180)
FEATURES = ["recency_days", "frequency", "monetary_inr"]
SEED = 2512


def read_web(database=ROOT / ".local" / "bloom.sqlite"):
    """Keep only the simulated storefront's retained purchases, read-only."""
    if not database.is_file():
        raise FileNotFoundError(
            "Generate the simulated database with python build.py --data-only"
        )
    with closing(
        sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        first, last, transit = db.execute(
            "SELECT min(day), max(day), max(elapsed) FROM sales WHERE channel='Web'"
        ).fetchone()
        if (
            not first
            or pd.Timestamp(first) > HISTORY_START
            or pd.Timestamp(last) < DATA_END
            or transit > SETTLEMENT.days
        ):
            raise ValueError(
                "Check the observation window and seven-day settlement assumption"
            )
        return pd.read_sql_query(
            """SELECT customer, day, revenue FROM sales
               WHERE channel = 'Web' AND kept = 1 ORDER BY customer, day, id""",
            db,
            parse_dates=["day"],
        )


def make_rfm(orders):
    """Use 180 order dates with a full week for delivery before scoring."""
    history = orders.loc[
        (orders.day >= HISTORY_START) & (orders.day < SNAPSHOT - SETTLEMENT)
    ]
    rfm = history.groupby("customer").agg(
        last_order=("day", "max"),
        frequency=("day", "size"),
        monetary_inr=("revenue", "sum"),
    )
    rfm["recency_days"] = (SNAPSHOT - rfm.pop("last_order")).dt.days
    return rfm[FEATURES]


def _model(k, seed):
    return KMeans(n_clusters=k, n_init=10, random_state=seed)


def cluster(rfm, candidates=(2, 3, 4, 5)):
    """Choose k on historical RFM only. Test repeatability on an 80% refit."""
    values = np.log1p(rfm[FEATURES].to_numpy(dtype=float))
    if len(np.unique(values, axis=0)) <= max(candidates):
        raise ValueError("Need more distinct customer profiles than candidate clusters")
    x = StandardScaler().fit_transform(values)
    rng = np.random.default_rng(SEED)
    sample = rng.choice(len(x), size=int(0.8 * len(x)), replace=False)
    refit = StandardScaler().fit(values[sample])
    comparison = refit.transform(values)
    candidates_table, labels = [], {}
    with threadpool_limits(limits=1):
        for k in candidates:
            labels[k] = _model(k, SEED).fit_predict(x)
            alternative = (
                _model(k, SEED + 1).fit(comparison[sample]).predict(comparison)
            )
            candidates_table.append(
                {
                    "k": k,
                    "silhouette": silhouette_score(
                        x, labels[k], sample_size=min(2000, len(x)), random_state=SEED
                    ),
                    "adjusted_rand": adjusted_rand_score(labels[k], alternative),
                    "smallest_share": np.bincount(labels[k], minlength=k).min()
                    / len(x),
                }
            )
    scores = pd.DataFrame(candidates_table).set_index("k")
    eligible = scores[(scores.smallest_share >= 0.05) & (scores.adjusted_rand >= 0.80)]
    if eligible.empty:
        raise ValueError("No stable partition with at least 5% in every group")
    chosen = eligible.silhouette.idxmax()
    scores["selected"] = scores.index == chosen
    # Give the highest historical mean spend the first label, independent of holdout.
    raw = pd.Series(labels[chosen], index=rfm.index)
    ranked = rfm.monetary_inr.groupby(raw).mean().sort_values(ascending=False).index
    groups = raw.map({label: f"S{i}" for i, label in enumerate(ranked, 1)})
    return groups.rename("segment"), scores


def summarize(rfm, groups, orders):
    """Freeze membership, then count subsequent buyers with zeroes for nonbuyers."""
    future = orders.loc[
        (orders.day >= SNAPSHOT) & (orders.day <= DATA_END - SETTLEMENT)
    ]
    scored = rfm.join(groups, validate="one_to_one")
    if scored.segment.isna().any():
        raise ValueError("Missing historical segment assignment")
    scored["returned"] = scored.index.isin(future.customer)
    summary = scored.groupby("segment").agg(
        buyers=("frequency", "size"),
        median_recency_days=("recency_days", "median"),
        mean_orders=("frequency", "mean"),
        mean_spend_inr=("monetary_inr", "mean"),
        repeat_buyers=("returned", "sum"),
        repeat_rate=("returned", "mean"),
    )
    # Wilson 95% intervals for proportions, including zero and one.
    n, p, z = summary.buyers, summary.repeat_rate, 1.96
    center = (p + z**2 / (2 * n)) / (1 + z**2 / n)
    half = z * np.sqrt((p * (1 - p) + z**2 / (4 * n)) / n) / (1 + z**2 / n)
    summary["lower_95"] = (center - half).clip(0, 1)
    summary["upper_95"] = (center + half).clip(0, 1)
    return summary.round(6).reset_index()


def main():
    orders = read_web()
    rfm = make_rfm(orders)
    groups, scores = cluster(rfm)
    summary = summarize(rfm, groups, orders)
    output = ROOT / "reports" / "segments.csv"
    output.parent.mkdir(exist_ok=True)
    summary.to_csv(output, index=False, lineterminator="\n")
    print(scores.round(4).to_string())
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
