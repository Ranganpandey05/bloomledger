"""Offline Power BI artifact checks. Desktop refresh is a separate acceptance step."""

import json
from pathlib import Path
import unittest
import re


class PowerBI(unittest.TestCase):
    def test_artifacts(self):
        root = Path(__file__).resolve().parents[1] / "powerbi"
        docs = [
            json.loads(p.read_bytes())
            for p in root.rglob("*")
            if p.suffix in (".json", ".pbip", ".pbir", ".pbism")
        ]
        self.assertEqual(len([d for d in docs if "$schema" in d]), 26)
        self.assertEqual(len(list(root.rglob("visual.json"))), 18)
        self.assertEqual(len(list(root.rglob("page.json"))), 2)
        tables = "\n".join(
            p.read_text(encoding="utf-8") for p in root.rglob("tables/*.tmdl")
        )
        self.assertEqual(len(re.findall(r"(?m)^\s*measure '", tables)), 18)
        self.assertIn("daily.csv", tables)
        self.assertIn("catalog.csv", tables)
        for visual in root.rglob("visual.json"):
            obj = json.loads(visual.read_bytes())
            self.assertEqual(visual.parent.name, obj["name"])
            self.assertGreater(obj["position"]["width"], 0)
