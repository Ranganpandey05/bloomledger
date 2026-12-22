"""Controlled examples and exhaustive checks for the allocation engine."""

from itertools import product
import json
import unittest

import numpy as np
import pandas as pd

from atlas.engine import _draws, _history, _optimize, _selection, analyze, simulate


def fixture(days=156):
    daily = pd.DataFrame(
        [
            {
                "date": day.date().isoformat(),
                "sku": "A1",
                "channel": channel,
                "units": units,
                "revenue": 2 + units * margin,
                "cost": 2,
                "ad_spend": 1,
            }
            for day in pd.date_range("2026-01-01", periods=days)
            for channel, units, margin in (("Shop", 4, 9), ("Market", 2, 1))
        ]
    )
    catalog = pd.DataFrame(
        [
            {
                "sku": "A1",
                "product": "Sun Serum",
                "category": "SPF",
                "stock": 9,
                "lead_days": 4,
            }
        ]
    )
    return daily, catalog


class ForecastChecks(unittest.TestCase):
    def test_constants_and_replay(self):
        report = analyze(*fixture())
        json.dumps(report, allow_nan=False)
        self.assertEqual(report["model"], "mean_28")
        self.assertEqual(report["validation_windows"], 3)
        self.assertEqual(
            {r["model"] for r in report["models"]}, {"naive_7", "mean_28", "ridge"}
        )
        self.assertEqual(report["test_start"], "2026-05-23")
        self.assertEqual(report["replay_demand"], 84)
        self.assertEqual(report["replay_stock"], 63)
        self.assertEqual(report["replay"][0]["contribution"], 54 * 9 + 9)
        row = report["forecasts"][0]
        self.assertEqual(row["forecast_30"], 180)
        self.assertEqual(row["cover_days"], 1.5)
        self.assertEqual(row["reorder"], 99)
        self.assertEqual(row["risk"], "Urgent")
        self.assertEqual(row["shortage_probability"], 1)

    def test_holdout_changes_only_scoring_and_refit(self):
        daily, catalog = fixture()
        base = analyze(daily, catalog)
        daily.loc[daily.date >= base["test_start"], ["units", "revenue"]] = [100, 0]
        after = analyze(daily, catalog.assign(stock=99999))
        for key in ("model", "replay_stock", "replay_decisions"):
            self.assertEqual(base[key], after[key])
        for original, new in zip(base["models"], after["models"]):
            self.assertEqual(original["validation_wape"], new["validation_wape"])
            self.assertNotEqual(original["test_wape"], new["test_wape"])
        self.assertEqual(
            base["replay"][0]["contribution"], after["replay"][0]["contribution"]
        )
        self.assertNotEqual(base["forecasts"], after["forecasts"])

    def test_zero_in_calendar_gap_and_no_validation_on_short_series(self):
        daily, catalog = fixture(3)
        short = analyze(daily.drop(index=[2, 3]), catalog)
        self.assertEqual(short["forecasts"][0]["daily_units"], 4)
        self.assertEqual(short["validation_windows"], 0)
        self.assertIsNone(short["test_start"])
        self.assertEqual(short["replay"], [])
        self.assertTrue(all(x["validation_wape"] is None for x in short["models"]))
        self.assertEqual(analyze(*fixture(1))["forecasts"][0]["daily_units"], 6)

    def test_no_volume_serializes_null_ratios(self):
        daily, catalog = fixture()
        empty = daily.assign(units=0, revenue=0, cost=0)
        result = analyze(empty, catalog)
        self.assertIsNone(result["forecasts"][0]["cover_days"])
        self.assertTrue(all(x["test_wape"] is None for x in result["models"]))
        case = simulate(empty, catalog, "A1", 100, 1, 0, 0.3)
        self.assertEqual(case["expected_demand"], 0)
        for p in case["policies"]:
            self.assertIsNone(p["fill_rate"])
            self.assertEqual(p["unused"], 100)
        json.dumps([case, result], allow_nan=False)

    def test_wape_weights_by_volume(self):
        y = np.full((56, 2), [9.0, 1.0])
        y[28:42] = [8.0, 2.0]
        _, rows, folds, split = _selection(y)
        self.assertEqual((folds, split), (1, 42))
        self.assertEqual(rows[0]["validation_wape"], 0.2)
        self.assertEqual(rows[0]["test_wape"], 0.1)

    def test_bounded_channel_history(self):
        h = _history(*fixture(1826))
        self.assertEqual(h.totals.shape, (1826, 1))
        self.assertEqual(h.units.shape, (98, 1, 2))
        with self.assertRaises(ValueError):
            _history(*fixture(1827))


class AllocationChecks(unittest.TestCase):
    def test_inventory_floor_and_paired_outcomes(self):
        result = simulate(*fixture(), "A1", 15, 1, 0, 0.5)
        json.dumps(result, allow_nan=False)
        self.assertTrue(result["floor_feasible"])
        opt, prop, equal = result["policies"]
        self.assertEqual(opt["allocation"], {"Market": 4, "Shop": 11})
        self.assertEqual(opt["contribution"], 103)
        self.assertEqual(prop["contribution"], 95)
        self.assertEqual(equal["contribution"], 71)
        self.assertFalse(equal["floor_met"])
        self.assertEqual(opt["fill_rate"], 15 / 24)
        self.assertEqual(opt["p10_contribution"], opt["contribution"])
        self.assertEqual(opt["p10_delta"], 8)
        self.assertEqual(opt["win_probability"], 1)
        self.assertEqual(prop["win_probability"], 0)

    def test_shortfall_rations_floor_and_respects_zero_stock(self):
        for stock in (0, 1, 7):
            result = simulate(*fixture(), "A1", stock, 1, 0, 0.5)
            self.assertFalse(result["floor_feasible"])
            for p in result["policies"]:
                self.assertEqual(sum(p["allocation"].values()), stock)
                self.assertFalse(p["floor_met"])
            if stock == 7:
                self.assertEqual(
                    result["policies"][0]["allocation"], {"Market": 2, "Shop": 5}
                )

    def test_exact_agreement_with_enumerated_constrained_optimum(self):
        rng = np.random.default_rng(314)
        for _ in range(25):
            sample = rng.integers(0, 6, size=(18, 3))
            margins = rng.integers(-2, 9, size=3)
            minimum = rng.integers(0, 3, size=3)
            stock = 6
            plan = _optimize(stock, minimum, margins, sample)
            self.assertTrue((plan >= minimum).all())
            self.assertLessEqual(plan.sum(), stock)
            brute = max(
                (np.minimum(sample, x) @ margins).sum()
                for x in product(range(stock + 1), repeat=3)
                if sum(x) <= stock and np.all(x >= minimum)
            )
            self.assertEqual((np.minimum(sample, plan) @ margins).sum(), brute)

    def test_fixed_ads_and_avoidable_negative_contribution(self):
        daily, catalog = fixture(30)
        daily.loc[daily.channel == "Market", "revenue"] = 0
        case = simulate(daily, catalog, "A1", 100, 1, 0, 0)
        adjusted = simulate(daily.assign(ad_spend=1_000), catalog, "A1", 100, 1, 0, 0)
        self.assertEqual(case, adjusted)
        self.assertEqual(case["policies"][0]["allocation"], {"Market": 0, "Shop": 16})

    def test_joint_block_sampling_and_seed(self):
        recent = np.array([[i, 2 * i] for i in range(15)])
        samples = _draws(recent, 10, np.array([70.0, 140.0]), np.random.default_rng(1))
        self.assertTrue(np.array_equal(samples[:, 1], 2 * samples[:, 0]))
        self.assertGreater(np.std(samples[:, 0]), 0)
        daily, catalog = fixture()
        daily.units = np.random.default_rng(101).integers(0, 12, len(daily))
        case = simulate(daily, catalog, "A1", 225, 1.5, 10, 0.3, 7)
        self.assertEqual(
            case,
            simulate(
                daily.sample(frac=1, random_state=1),
                catalog,
                "A1",
                225,
                1.5,
                10,
                0.3,
                7,
            ),
        )
        self.assertEqual(case["horizon_days"], 14)
        totals = [p["served"] + p["unfilled"] for p in case["policies"]]
        self.assertLess(max(totals) - min(totals), 0.021)
        for policy in case["policies"]:
            self.assertAlmostEqual(
                policy["unused"] + policy["served"], 225, delta=0.011
            )

    def test_invalid_scenario_bounds(self):
        daily, catalog = fixture(1)
        for sku, stock, surge, delay, floor in [
            ("Missing", 1, 1, 1, 0),
            ("A1", -1, 1, 0, 0),
            ("A1", 2, 4.1, 0, 0),
            ("A1", 2, 1, 31, 0),
            ("A1", 2, 1, 0, 1.1),
        ]:
            with self.assertRaises(ValueError):
                simulate(daily, catalog, sku, stock, surge, delay, floor)
