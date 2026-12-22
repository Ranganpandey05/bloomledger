import json
import unittest
from fastapi.testclient import TestClient
from atlas.api import app
from atlas.data import load, ROOT
from atlas.segments import read_web, make_rfm, cluster, summarize
import pandas as pd


class Integration(unittest.TestCase):
    def test_routes(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/health").json()["daily_rows"], 36457)
            self.assertEqual(
                client.get("/api/analysis").json(),
                json.loads((ROOT / "reports/evidence.json").read_text()),
            )
            url = "/api/scenario?sku=6&stock=500&delay=7&surge=1.25&floor=0.3"
            self.assertEqual(
                client.get(url).json(),
                json.loads((ROOT / "reports/scenario.json").read_text()),
            )
            self.assertEqual(
                client.get("/api/scenario?sku=missing&stock=0").status_code, 404
            )
            for param in ("stock=-1", "delay=31", "floor=2", "surge=0"):
                self.assertEqual(client.get(url + "&" + param).status_code, 422)

    def test_data(self):
        d, c = load()
        self.assertEqual(len(c), 25)
        self.assertEqual((d.revenue - d.cost - d.ad_spend).sum(), 4945518)
        raw = (ROOT / "data/daily.csv").read_bytes()
        for bad in (
            raw + b"2025-01-01,1,Market A,0,0,0,0\n",
            raw.replace(b"2025-01-01", b"2025-02-31", 1),
            raw[:20],
        ):
            with self.assertRaises(ValueError):
                load(bad)

    def test_segments(self):
        orders = read_web()
        rfm = make_rfm(orders)
        group, scores = cluster(rfm)
        out = summarize(rfm, group, orders)
        self.assertEqual(out.buyers.sum(), 4534)
        self.assertTrue((out.repeat_buyers <= out.buyers).all())
        self.assertTrue((out.lower_95 <= out.repeat_rate).all())
        self.assertTrue((out.repeat_rate <= out.upper_95).all())
        pd.testing.assert_frame_equal(rfm, make_rfm(orders[orders.day < "2026-05-01"]))
        self.assertEqual(scores.selected.sum(), 1)
