"""Deterministic, fictional personal-care retailer. All monetary amounts in whole INR."""

from datetime import date, timedelta
from random import Random

START = date(2025, 1, 1)
END = date(2026, 6, 30)
# name, base daily orders, commission %, COD share, daily media budget
CHANNELS = [
    ("Web", 36, 2, 0.52, 4100),
    ("Market A", 26, 17, 0.32, 2700),
    ("Market B", 17, 21, 0.23, 1900),
    ("Market C", 12, 16, 0.46, 1200),
    ("Quick", 10, 24, 0, 950),
]
CATALOG = {
    "Hair": ["Root serum", "Daily shampoo", "Repair mask", "Scalp tonic", "Hair oil"],
    "Sun": ["SPF fluid", "Sun stick", "SPF gel", "Sun mist", "Body SPF"],
    "Face": ["Barrier cream", "Face wash", "Night serum", "Toner", "Clay mask"],
    "Body": ["Body milk", "Hand cream", "Body wash", "Foot cream", "Body scrub"],
    "Lip": ["Tint balm", "Lip butter", "Lip mask", "Clear balm", "Lip scrub"],
}


def simulate():
    rng = Random(2512)
    products = []
    for group, names in CATALOG.items():
        for i, name in enumerate(names):
            price = (599, 399, 499, 349, 299)[i] - (150 if group == "Lip" else 0)
            products.append(
                (
                    len(products) + 1,
                    name,
                    group,
                    price,
                    round(price * rng.uniform(0.25, 0.4)),
                    rng.randint(9, 20),
                )
            )
    orders, ads = [], []
    buyers = {c[0]: [] for c in CHANNELS}
    for t in range((END - START).days + 1):
        day = START + timedelta(days=t)
        event = day.day in (1, 2, 3, 25, 26) or day.month == 11
        season = day.month in (3, 4, 5, 6)
        for channel, base, fee, cod, budget in CHANNELS:
            scale = (
                (1 + t / 1300)
                * (1.24 if event else 1)
                * (1.10 if day.weekday() > 4 else 1)
            )
            # Simulated bid inflation and diminishing reach on one channel.
            pressure = channel == "Market B" and t >= 455
            spend = round(
                budget * scale * rng.uniform(0.87, 1.13) * (1.55 if pressure else 1)
            )
            for campaign, cost in [
                ("Discovery", round(spend * 0.67)),
                ("Remarketing", spend - round(spend * 0.67)),
            ]:
                ads.append((day.isoformat(), channel, campaign, cost))
            for _ in range(round(base * scale * rng.uniform(0.77, 1.23))):
                pool = buyers[channel]
                if pool and rng.random() < (0.49 if channel == "Web" else 0.32):
                    customer, old_sku = rng.choice(
                        pool[-2000:] if len(pool) > 2000 else pool
                    )
                else:
                    customer, old_sku = len(orders) + 1, None
                sku = (
                    old_sku
                    if old_sku and rng.random() < 0.55
                    else rng.choices(
                        range(1, 26),
                        weights=[
                            (6, 3, 2, 1, 1)[j % 5]
                            * (1.8 if season and 5 <= j < 10 else 1)
                            for j in range(25)
                        ],
                    )[0]
                )
                tier = rng.choices([1, 2, 3], [44, 34, 22])[0]
                method = "COD" if rng.random() < cod else "Prepaid"
                qty = rng.choices([1, 2, 3], [79, 18, 3])[0]
                _, _, _, price, cost, _ = products[sku - 1]
                gmv = price * qty
                discount = round(
                    gmv * ((0.18 if event else 0.06) + (0.04 if qty > 1 else 0))
                )
                paid = gmv - discount
                risk = (
                    (0.06 + 0.05 * (tier - 1) + (0.10 if paid < 399 else 0))
                    if method == "COD"
                    else 0.022
                )
                status = (
                    "RTO"
                    if rng.random() < risk
                    else ("Refund" if rng.random() < 0.035 else "Kept")
                )
                if status == "Kept":
                    pool.append((customer, sku))
                campaign = rng.choices(
                    ["Discovery", "Remarketing", "Organic"],
                    [51, 10, 39] if not old_sku else [10, 42, 48],
                )[0]
                ship = (
                    38
                    + 7 * tier
                    + 9 * (qty - 1)
                    + (40 if status != "Kept" else 0)
                    + (12 if method == "COD" else 0)
                )
                promise = 1 if channel == "Quick" else tier + 2
                days = promise + rng.choices([-1, 0, 1, 2], [48, 39, 10, 3])[0]
                commission = round(paid * fee / 100) if status == "Kept" else 0
                settlement = (paid if status == "Kept" else 0) - commission - ship
                orders.append(
                    (
                        len(orders) + 1,
                        day.isoformat(),
                        channel,
                        customer,
                        sku,
                        qty,
                        tier,
                        method,
                        campaign,
                        status,
                        gmv,
                        discount,
                        cost * qty if status == "Kept" else 0,
                        ship,
                        commission,
                        settlement,
                        promise,
                        days,
                    )
                )
    # Deliberate defects, each isolated so the audit trail is easy to check.
    raw = orders + orders[:13]
    for block, (column, bad) in enumerate(
        [(8, None), (11, 9999), (15, 123456), (17, None)]
    ):
        for index in range(100 + block * 10, 108 + block * 10):
            row = list(raw[index])
            row[column] = bad
            raw[index] = tuple(row)
    return products, raw, ads


def validate(raw):
    accepted, errors, seen = [], [], set()
    for i, row in enumerate(raw, 1):
        (
            key,
            _,
            _,
            _,
            _,
            _,
            _,
            _,
            campaign,
            status,
            gross,
            promo,
            _,
            freight,
            fee,
            payout,
            _,
            days,
        ) = row
        expected = (gross - promo if status == "Kept" else 0) - freight - fee
        if key in seen:
            reason = "Duplicate ID"
        elif not campaign:
            reason = "Missing campaign"
        elif not 0 <= promo <= gross:
            reason = "Invalid discount"
        elif days is None or days < 0:
            reason = "Invalid transit time"
        elif expected != payout:
            reason = "Payout mismatch"
        else:
            seen.add(key)
            accepted.append(row)
            continue
        errors.append((i, key, reason))
    return accepted, errors
