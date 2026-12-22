"""Trailing demand baselines and a hypothetical inventory scenario."""

from datetime import timedelta
from statistics import mean, pstdev
from math import ceil
from .simulate import START, END

WINDOWS = (7, 28, 56)


def project(values, cutoff, window):
    # cutoff is the first unobserved day.
    return 30 * mean(values[cutoff - window : cutoff])


def inventory(db):
    n = (END - START).days + 1
    units = {row[0]: [0] * n for row in db.execute("SELECT sku FROM products")}
    for sku, day, qty in db.execute(
        "SELECT sku,CAST(julianday(day)-julianday(?) AS INT),SUM(qty) FROM orders GROUP BY sku,day",
        (str(START),),
    ):
        units[sku][day] = qty
    tests = []
    for split in (120, 90, 60, 30):
        for window in WINDOWS:
            cutoff = n - split
            actual = sum(sum(v[cutoff : cutoff + 30]) for v in units.values())
            error = sum(
                abs(project(v, cutoff, window) - sum(v[cutoff : cutoff + 30]))
                for v in units.values()
            )
            tests.append(
                dict(
                    start=str(START + timedelta(days=cutoff)),
                    phase="Test" if split == 30 else "Validation",
                    window=window,
                    actual=actual,
                    absolute_error=round(error, 3),
                    wape=round(error / actual, 6),
                )
            )
    best = min(
        WINDOWS,
        key=lambda w: sum(
            t["absolute_error"]
            for t in tests
            if t["window"] == w and t["phase"] == "Validation"
        ),
    )
    total = db.execute("SELECT SUM(revenue) FROM sales").fetchone()[0]
    cumulative = 0
    output, ledger = [], []
    query = """SELECT sku,product,category,lead,SUM(revenue) AS net
               FROM products JOIN sales USING(sku) GROUP BY sku ORDER BY net DESC,sku"""
    for sku, name, category, lead, net in db.execute(query):
        v = units[sku]
        estimate = project(v, n, best)
        speed = estimate / 30
        abc = (
            "A"
            if cumulative < 0.8 * total
            else "B"
            if cumulative < 0.95 * total
            else "C"
        )
        cumulative += net
        weeks = [sum(v[i : i + 7]) for i in range(n - 84, n, 7)]
        cv = pstdev(weeks) / mean(weeks)
        xyz = "X" if cv <= 0.15 else "Y" if cv <= 0.30 else "Z"
        # Construct a 30-day movement scenario with one receipt at the start.
        supply_days = {1: 5, 6: 7, 14: 6, 20: 8, 12: 12}.get(sku, 16 + (sku * 13) % 37)
        stock = round(supply_days * mean(v[-56:]))
        opening = sum(v[-30:])
        for i in range(n - 30, n):
            receipt = stock if i == n - 30 else 0
            closing = opening + receipt - v[i]
            ledger.append(
                dict(
                    sku=sku,
                    day=str(START + timedelta(days=i)),
                    opening=opening,
                    received=receipt,
                    dispatched=v[i],
                    closing=closing,
                )
            )
            opening = closing
        cover = stock / speed
        risk = "Urgent" if cover < lead else "Watch" if cover < lead + 7 else "OK"
        reorder = max(0, ceil((lead + 7 + 7) * speed - stock)) if risk != "OK" else 0
        output.append(
            dict(
                sku=sku,
                product=name,
                category=category,
                lead=lead,
                stock=stock,
                daily=round(speed, 3),
                forecast=round(estimate),
                cover=round(cover, 1),
                risk=risk,
                reorder=reorder,
                abc=abc,
                xyz=xyz,
            )
        )
    output.sort(key=lambda r: r["cover"] - r["lead"])
    return dict(inventory=output, backtest=tests, movement=ledger)
