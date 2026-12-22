"""Run after build.py to compare the deliverables with their source facts."""

import csv
import json
import sqlite3
import unittest
from collections import Counter
from openpyxl import load_workbook
from build import ROOT, DB, OUT
from practice import TASKS
from src.inventory import project
from src.simulate import simulate, validate


def report(name):
    with (OUT / (name + ".csv")).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
        cls.monthly = report("monthly")

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def value(self, sql):
        return self.db.execute(sql).fetchone()[0]

    def test_quarantine(self):
        _, raw, _ = simulate()
        valid, errors = validate(raw)
        self.assertEqual(len(valid) + len(errors), len(raw))
        self.assertEqual(len(valid), self.value("SELECT COUNT(*) FROM orders"))
        self.assertEqual(
            Counter(r[2] for r in errors),
            Counter(
                {
                    "Duplicate ID": 13,
                    "Missing campaign": 8,
                    "Invalid discount": 8,
                    "Payout mismatch": 8,
                    "Invalid transit time": 8,
                }
            ),
        )
        self.assertEqual(len(report("exceptions")), 45)

    def test_spend_grain(self):
        self.assertEqual(len(self.monthly), 90)
        for key, sql in [
            ("orders", "SELECT COUNT(*) FROM orders"),
            ("spend", "SELECT SUM(spend) FROM ads"),
            ("attributed", "SELECT SUM(revenue) FROM sales WHERE campaign!='Organic'"),
        ]:
            self.assertEqual(sum(int(r[key]) for r in self.monthly), self.value(sql))

    def test_waterfall(self):
        for row in self.monthly:
            self.assertEqual(
                int(row["gross"])
                - sum(
                    int(row[k])
                    for k in (
                        "discounts",
                        "reversals",
                        "freight",
                        "fees",
                        "cogs",
                        "spend",
                    )
                ),
                int(row["cm2"]),
            )
        self.assertEqual(
            self.value(
                "SELECT SUM(cm2) FROM monthly WHERE channel='Market B' AND month>='2026-04'"
            ),
            -57279,
        )

    def test_cohort_bounds(self):
        rows = report("cohorts")
        self.assertEqual(
            sum(int(r["buyers"]) for r in rows if r["age"] == "0"),
            self.value(
                "SELECT COUNT(DISTINCT customer) FROM orders WHERE status='Kept'"
            ),
        )
        self.assertTrue(all(0 <= int(r["active"]) <= int(r["buyers"]) for r in rows))
        self.assertEqual([r["age"] for r in rows if r["cohort"] == "2026-06"], ["0"])

    def test_stock_flow(self):
        last = {}
        for r in report("movement"):
            sku = r["sku"]
            if sku in last:
                self.assertEqual(last[sku], int(r["opening"]))
            last[sku] = int(r["opening"]) + int(r["received"]) - int(r["dispatched"])
            self.assertEqual(last[sku], int(r["closing"]))
        self.assertEqual(len(last), 25)
        for r in report("inventory"):
            self.assertEqual(last[r["sku"]], int(r["stock"]))
            self.assertEqual(r["risk"] == "Urgent", float(r["cover"]) < int(r["lead"]))

    def test_forecast(self):
        self.assertEqual(project([1] * 28 + [1000] * 30, 28, 28), 30)
        rows = report("backtest")
        best = min(
            (7, 28, 56),
            key=lambda n: sum(
                float(r["absolute_error"])
                for r in rows
                if r["phase"] == "Validation" and int(r["window"]) == n
            ),
        )
        self.assertEqual(best, 28)
        holdout = next(
            r for r in rows if r["phase"] == "Test" and int(r["window"]) == best
        )
        self.assertAlmostEqual(float(holdout["wape"]), 0.077868, places=5)

    def test_dashboard(self):
        doc = (ROOT / "retail.html").read_text(encoding="utf-8")
        data = json.JSONDecoder().raw_decode(doc.split("const data=", 1)[1])[0]
        self.assertEqual(
            sum(r["revenue"] for r in data["monthly"]),
            self.value("SELECT SUM(revenue) FROM sales"),
        )
        self.assertEqual(len(data["inventory"]), 25)

    def test_excel(self):
        book = load_workbook(OUT / "Weekly-Review.xlsx", data_only=True)
        self.assertEqual(round(book["Prepaid"]["H14"].value), 2374)
        self.assertAlmostEqual(
            book["Prepaid"]["G22"].value, book["Prepaid"]["H14"].value
        )
        self.assertLess(book["Prepaid"]["G19"].value, 0)
        self.assertFalse(
            any(
                cell.data_type == "e" for sheet in book for row in sheet for cell in row
            )
        )
        book.close()

    def test_lab(self):
        for _, sql, _ in TASKS:
            self.assertTrue(0 < len(self.db.execute(sql).fetchall()) <= 50)
