"""Forecast pooled SKU demand and ration stock until the next receipt."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import ecdf
from sklearn.linear_model import Ridge

HORIZON = 14
DRAWS = 1000
POLICIES = ("optimized", "proportional", "equal")


@dataclass
class _History:
    dates: pd.DatetimeIndex
    items: pd.DataFrame
    channels: list[str]
    first_seen: np.ndarray
    totals: np.ndarray  # day x SKU
    units: np.ndarray  # most recent 98 days x SKU x channel
    margin: np.ndarray


def _history(daily, catalog):
    if daily.empty or catalog.empty:
        raise ValueError("Expected at least one transaction and one catalog item")
    if (
        len(daily) > 150_000
        or len(catalog) > 250
        or not catalog.lead_days.between(1, 90).all()
    ):
        raise ValueError(
            "Expected at most 150,000 records, 250 SKUs and 1-90 day leads"
        )
    items = catalog.assign(sku=catalog.sku.astype(str)).set_index("sku").sort_index()
    data = daily.assign(
        sku=daily.sku.astype(str),
        date=pd.to_datetime(daily.date).dt.normalize(),
        channel=daily.channel.astype(str),
        margin=daily.revenue - daily.cost,
    )
    if not items.index.is_unique or not data.sku.isin(items.index).all():
        raise ValueError("Each sales SKU must have exactly one catalog row")
    channels = sorted(data.channel.unique())
    if len(channels) > 30 or (data.date.max() - data.date.min()).days > 1825:
        raise ValueError("Maximum of 30 channels and 1,826 calendar days")
    dates = pd.date_range(data.date.min(), data.date.max())
    days = dates.get_indexer(data.date)
    skus = items.index.get_indexer(data.sku)
    names = pd.Index(channels).get_indexer(data.channel)
    first_seen = np.full(len(channels), len(dates))
    np.minimum.at(first_seen, names, days)
    totals = np.zeros((len(dates), len(items)))
    np.add.at(totals, (days, skus), data.units.to_numpy(float))
    # Only forecasts need all dates. The channel cube needs the last 12 weeks
    # preceding the holdout plus the holdout itself, even for five-year inputs.
    begin = max(0, len(dates) - 84 - HORIZON)
    active = days >= begin
    cells = (days[active] - begin, skus[active], names[active])
    units = np.zeros((len(dates) - begin, len(items), len(channels)))
    margin = np.zeros_like(units)
    np.add.at(units, cells, data.units.to_numpy(float)[active])
    np.add.at(margin, cells, data.margin.to_numpy(float)[active])
    return _History(dates, items, channels, first_seen, totals, units, margin)


def _predict(y, model):
    """One rate per SKU. Every training label must end by the forecast origin."""
    if model != "ridge":
        window = {"mean_28": 28, "naive_7": 7}[model]
        return y[-window:].mean(axis=0)
    prefix = np.vstack((np.zeros(y.shape[1]), y.cumsum(axis=0)))

    def features(t):
        return np.stack(
            [
                (prefix[t] - prefix[t - 7]) / 7,
                (prefix[t - 7] - prefix[t - 14]) / 7,
                (prefix[t - 14] - prefix[t - 28]) / 14,
                (prefix[t - 28] - prefix[t - 56]) / 28,
            ],
            axis=-1,
        ).reshape(-1, 4)

    origins = np.arange(56, len(y) - HORIZON + 1)
    labels = (prefix[origins + HORIZON] - prefix[origins]) / HORIZON
    estimator = Ridge(alpha=10, fit_intercept=False, solver="svd")
    estimator.fit(features(origins), labels.reshape(-1))
    return estimator.predict(features(len(y))).clip(min=0)


def _ratio(numerator, denominator):
    return round(float(numerator / denominator), 6) if denominator else None


def _selection(y):
    """The last fortnight is sealed until a single global model has been picked."""
    split = len(y) - HORIZON
    test = split >= 28
    origins = sorted(t for t in (split - HORIZON * j for j in range(1, 4)) if t >= 28)
    names = ["mean_28", "naive_7"]
    if origins and origins[0] >= 84:
        names.append("ridge")
    errors = dict.fromkeys(names, 0.0)
    observed = 0.0
    for t in origins:
        actual = y[t : t + HORIZON].sum(axis=0)
        observed += actual.sum()
        for name in names:
            errors[name] += np.abs(_predict(y[:t], name) * HORIZON - actual).sum()
    chosen = min(errors, key=errors.get) if observed else "mean_28"
    rows = []
    for name in names:
        score = None
        if test:
            actual = y[split:].sum(axis=0)
            estimate = _predict(y[:split], name) * HORIZON
            score = _ratio(np.abs(estimate - actual).sum(), actual.sum())
        rows.append(
            {
                "model": name,
                "validation_wape": _ratio(errors[name], observed),
                "test_wape": score,
            }
        )
    return chosen, rows, len(origins), split if test else None


def _inputs(history, stop, model):
    end = len(history.units) - (len(history.dates) - stop)
    recent = history.units[:end][-84:]
    volume = recent.sum(axis=0)
    # Split the pooled forecast with a slower-moving 12-week channel mix.
    base = _predict(history.totals[:stop], model)
    rates = base[:, None] * volume / np.maximum(volume.sum(axis=1, keepdims=True), 1)
    margins = history.margin[:end][-84:].sum(axis=0) / np.maximum(volume, 1)
    return recent, rates, margins


def _draws(recent, horizon, demand, rng):
    """Joint circular seven-day blocks preserve co-movement across channels."""
    # A circular block sum for each possible starting day. Avoid materialising
    # an array of (simulations, days, channels) for every SKU.
    week, extra = divmod(horizon, 7)
    starts = np.arange(len(recent))
    prefix = np.vstack(
        (
            np.zeros(recent.shape[1]),
            recent[np.arange(len(recent) + 7) % len(recent)].cumsum(axis=0),
        )
    )
    result = np.zeros((DRAWS, recent.shape[1]))
    for length, count in ((7, week), (extra, int(extra > 0))):
        if count:
            blocks = prefix[starts + length] - prefix[starts]
            indices = rng.integers(len(recent), size=(DRAWS, count))
            result += blocks[indices].sum(axis=1)
    scale = horizon * recent.mean(axis=0)
    result *= np.divide(demand, scale, out=np.zeros_like(scale), where=scale > 0)
    # Random rounding retains the expectation for sparse channels.
    return np.floor(result + rng.random(result.shape)).astype(np.int64)


def _split(stock, weights):
    """Largest remainder rounding, with ties broken by sorted channel name."""
    if weights.sum() == 0:
        return np.zeros(len(weights), dtype=np.int64)
    quotas = stock * (weights / weights.sum())
    units = np.floor(quotas).astype(np.int64)
    order = np.argsort(units - quotas, kind="stable")
    units[order[: stock - units.sum()]] += 1
    return units


def _optimize(stock, minimum, margins, samples):
    """Exact integer optimum for the planning sample via decreasing marginal values."""
    if minimum.sum() > stock:
        return _split(stock, minimum)
    units = minimum.copy()
    free = stock - units.sum()
    if not free:
        return units
    segments = []
    for j, margin in enumerate(margins):
        if margin <= 0:
            continue
        # Every unit up to the next distinct demand has identical sale probability.
        sf = ecdf(samples[:, j]).sf
        start, probability = 0, 1.0
        for end, following in zip(sf.quantiles, sf.probabilities):
            end = int(end)
            width = end - max(start, units[j])
            if width > 0:
                segments.append((-margin * probability, j, width))
            start, probability = end, following
    for _, j, width in sorted(segments):
        take = min(free, width)
        units[j] += take
        free -= take
        if free == 0:
            break
    return units


def _plans(stock, floor, demand, margins, samples):
    # Guard against ceil(3.0000000000000004) for integral quotas.
    minimum = np.ceil(np.nextafter(floor * demand, 0)).astype(np.int64)
    return minimum, {
        "optimized": _optimize(stock, minimum, margins, samples),
        "proportional": _split(stock, demand),
        "equal": _split(stock, np.ones_like(demand)),
    }


def _performance(alloc, units, margins, stock, reference):
    served = np.minimum(alloc, units)
    contributions = served @ margins
    delta = contributions - reference
    total = served.sum()
    return {
        "contribution": round(float(contributions.mean()), 2),
        "p10_contribution": round(float(np.quantile(contributions, 0.1)), 2),
        "win_probability": float(np.mean(delta > 1e-8)),
        "p10_delta": round(float(np.quantile(delta, 0.1)), 2),
        "mean_delta": round(float(delta.mean()), 2),
        "fill_rate": _ratio(total, units.sum()),
        "unfilled": round(float((units - served).sum(axis=1).mean()), 2),
        "served": round(float(served.sum(axis=1).mean()), 2),
        "unused": round(float(stock - served.sum(axis=1).mean()), 2),
    }


def _replay(history, stop, model):
    """Replay historical orders with an ex ante scarcity budget and frozen margins."""
    recent, rates, margins = _inputs(history, stop, model)
    realized = history.units[-HORIZON:].sum(axis=0)
    served = {p: np.zeros_like(realized) for p in POLICIES}
    inventory = 0
    rng = np.random.default_rng(42)
    decisions = []
    eligible = history.first_seen < stop
    channels = [name for name, known in zip(history.channels, eligible) if known]
    for i, demand in enumerate(rates[:, eligible] * HORIZON):
        capacity = int(np.floor(0.75 * demand.sum() + 1e-9))
        inventory += capacity
        # A newly introduced channel has no pre-origin signal. It receives no
        # reserved units, but all of its realised demand counts against service.
        if capacity == 0:
            plans = {policy: np.zeros(len(channels), dtype=int) for policy in POLICIES}
        else:
            planning = _draws(recent[:, i][:, eligible], HORIZON, demand, rng)
            _, plans = _plans(capacity, 0.30, demand, margins[i, eligible], planning)
        for policy, alloc in plans.items():
            served[policy][i, eligible] = np.minimum(alloc, realized[i, eligible])
            decisions.append(
                {
                    "sku": str(history.items.index[i]),
                    "policy": policy,
                    "stock": capacity,
                    "allocation": dict(zip(channels, alloc.tolist())),
                }
            )
    rows = [
        {
            "policy": policy,
            "contribution": round(float((sales * margins).sum()), 2),
            "fill_rate": _ratio(sales.sum(), realized.sum()),
            "served": int(sales.sum()),
            "unfilled": int(realized.sum() - sales.sum()),
        }
        for policy, sales in served.items()
    ]
    return rows, inventory, int(realized.sum()), decisions


def _date(timestamp):
    return timestamp.date().isoformat()


def analyze(daily: pd.DataFrame, catalog: pd.DataFrame) -> dict:
    """Backtest forecasts and allocations, then refit using all available history."""
    history = _history(daily, catalog)
    model, scores, folds, split = _selection(history.totals)
    replay, stock_total, realized, decisions = [], None, None, []
    if split is not None:
        replay, stock_total, realized, decisions = _replay(history, split, model)
    recent, rates, margins = _inputs(history, len(history.dates), model)
    forecasts, channels = [], []
    rng = np.random.default_rng(42)
    for i, (sku, row) in enumerate(history.items.iterrows()):
        stock, lead = int(row.stock), int(row.lead_days)
        speed = float(rates[i].sum())
        cover = stock / speed if speed else None
        risk = "OK"
        if cover is not None:
            risk = "Urgent" if cover < lead else "Watch" if cover < lead + 7 else "OK"
        units = _draws(recent[:, i], lead, rates[i] * lead, rng)
        forecasts.append(
            {
                "sku": sku,
                "product": str(row["product"]),
                "category": str(row.category),
                "stock": stock,
                "lead_days": lead,
                "daily_units": round(speed, 6),
                "forecast_30": round(30 * speed, 2),
                "cover_days": None if cover is None else round(cover, 2),
                "risk": risk,
                "shortage_probability": float(np.mean(units.sum(axis=1) > stock)),
                "reorder": max(0, int(np.ceil(speed * (lead + 14) - 1e-9)) - stock)
                if risk != "OK"
                else 0,
            }
        )
        for j, name in enumerate(history.channels):
            channels.append(
                {
                    "sku": sku,
                    "channel": name,
                    "daily_units": round(float(rates[i, j]), 6),
                    "unit_margin": round(float(margins[i, j]), 4),
                }
            )
    return {
        "as_of": _date(history.dates[-1]),
        "days": len(history.dates),
        "model": model,
        "horizon_days": HORIZON,
        "validation_windows": folds,
        "test_start": _date(history.dates[split]) if split is not None else None,
        "test_end": _date(history.dates[-1]) if split is not None else None,
        "models": scores,
        "forecasts": forecasts,
        "channels": channels,
        "replay": replay,
        "replay_stock": stock_total,
        "replay_demand": realized,
        "replay_decisions": decisions,
    }


def simulate(
    daily: pd.DataFrame,
    catalog: pd.DataFrame,
    sku: str,
    stock: int,
    surge: float,
    delay: int,
    floor: float,
    seed: int = 42,
) -> dict:
    """Compare three fixed allocations on the same independent evaluation draws."""
    for label, n in (("stock", stock), ("delay", delay), ("seed", seed)):
        if isinstance(n, bool) or not isinstance(n, (int, np.integer)) or n < 0:
            raise ValueError(f"{label} must be a nonnegative integer")
    if not 1 <= surge <= 4 or not 0 <= floor <= 1 or delay > 30:
        raise ValueError("Expected surge 1–4, floor 0–1 and delay 0–30 days")
    history = _history(daily, catalog)
    if sku not in history.items.index:
        raise ValueError("Unknown SKU")
    i = history.items.index.get_loc(sku)
    horizon = int(history.items.iloc[i].lead_days) + int(delay)
    model, _, _, _ = _selection(history.totals)
    recent, rates, margins = _inputs(history, len(history.dates), model)
    demand = rates[i] * surge * horizon
    planning_rng, evaluation_rng = map(
        np.random.default_rng, np.random.SeedSequence(seed).spawn(2)
    )
    planning = _draws(recent[:, i], horizon, demand, planning_rng)
    evaluation = _draws(recent[:, i], horizon, demand, evaluation_rng)
    minimum, plans = _plans(stock, floor, demand, margins[i], planning)
    reference = np.minimum(plans["proportional"], evaluation) @ margins[i]
    return {
        "sku": str(sku),
        "stock": int(stock),
        "surge": float(surge),
        "delay": int(delay),
        "floor": float(floor),
        "seed": int(seed),
        "model": model,
        "horizon_days": horizon,
        "draws": DRAWS,
        "expected_demand": round(float(demand.sum()), 2),
        "floor_feasible": bool(minimum.sum() <= stock),
        "shortage_probability": float(np.mean(evaluation.sum(axis=1) > stock)),
        "channels": [
            {
                "channel": name,
                "unit_margin": round(float(margins[i, j]), 4),
                "daily_units": round(float(rates[i, j]), 6),
                "demand": round(float(demand[j]), 2),
                "minimum": int(minimum[j]),
            }
            for j, name in enumerate(history.channels)
        ],
        "policies": [
            {
                "policy": policy,
                "allocation": dict(zip(history.channels, alloc.tolist())),
                "floor_met": bool(np.all(alloc >= minimum)),
                **_performance(alloc, evaluation, margins[i], stock, reference),
            }
            for policy, alloc in plans.items()
        ],
    }
