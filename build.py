"""Run from any working directory with Python 3.10+."""

import argparse
from pathlib import Path
import json
import csv
import sqlite3
from src.simulate import simulate, validate
from src.inventory import inventory

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "reports"
DB = ROOT / ".local" / "bloom.sqlite"


def load(db):
    products, raw, ads = simulate()
    clean, errors = validate(raw)
    db.execute("PRAGMA foreign_keys=ON")
    for script in sorted((ROOT / "sql").glob("*.sql")):
        db.executescript(script.read_text(encoding="utf-8"))
    with db:
        for table, rows in [("products", products), ("orders", clean), ("ads", ads)]:
            marks = ",".join("?" for _ in rows[0])
            db.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)
    return [dict(source_row=i, order_id=k, reason=r) for i, k, r in errors]


def export(rows, name):
    with (OUT / (name + ".csv")).open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def build(data_only=False):
    DB.parent.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    data = {"exceptions": load(db)}
    for view in [
        "monthly",
        "weekly",
        "campaigns",
        "payments",
        "cohorts",
        "second_purchase",
        "products",
    ]:
        data[view] = [dict(row) for row in db.execute(f"SELECT * FROM {view}")]
    data.update(inventory(db))
    data["sample"] = [
        dict(row) for row in db.execute("SELECT * FROM orders ORDER BY id LIMIT 100")
    ]
    for key, sql in [
        ("orders", "SELECT COUNT(*) FROM orders"),
        ("spend", "SELECT SUM(spend) FROM ads"),
        ("revenue", "SELECT SUM(revenue) FROM sales"),
    ]:
        amount = sum(row[key] for row in data["monthly"])
        if amount != db.execute(sql).fetchone()[0]:
            raise ValueError(f"Failed reconciliation for {key}")
        print(key, amount)
    with sqlite3.connect(DB) as disk:
        db.backup(disk)
    disk.close()
    db.close()
    for name, rows in data.items():
        export(rows, name)
    if not data_only:
        from src.excel import write_excel

        template = (ROOT / "src" / "dashboard.html").read_text(encoding="utf-8")
        if template.count("__DATA__") != 1:
            raise ValueError("Expected one dashboard data placeholder")
        payload = json.dumps(
            {
                k: v
                for k, v in data.items()
                if k
                in (
                    "monthly",
                    "campaigns",
                    "payments",
                    "inventory",
                    "cohorts",
                    "second_purchase",
                )
            },
            separators=(",", ":"),
        )
        (ROOT / "retail.html").write_text(
            template.replace("__DATA__", payload), encoding="utf-8"
        )
        write_excel(OUT / "Weekly-Review.xlsx", data)
    print(f"Saved database and reports. Quarantined {len(data['exceptions'])} rows.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-only",
        action="store_true",
        help="Build SQLite and CSV files using only the standard library",
    )
    build(parser.parse_args().data_only)
