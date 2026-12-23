"""Cross-check Spark output against the independent SQLite monthly export."""
import csv
import json
from pathlib import Path
root = Path(__file__).resolve().parent
with (root.parent/"reports"/"monthly.csv").open(encoding="utf-8-sig",newline="") as f:
    reference={(r["month"],r["channel"]): r for r in csv.DictReader(f)}
rows=json.loads((root/"monthly.json").read_text())
seen=set()
prior={}
for r in sorted(rows, key=lambda x:(x["month"],x["channel"])):
    key=(r["month"][:7],r["channel"])
    if key in seen:
        raise ValueError(f"Duplicate {key}")
    seen.add(key)
    old=reference[key]
    expected=[int(old[x]) for x in ("revenue","spend","cm2")]
    previous=prior.get(key[1])
    lag=None if previous is None else expected[2]-previous
    if [r["net_sales"],r["ads"],r["cm2"]]!=expected or r["change_cm2"]!=lag:
        raise ValueError(f"Reconciliation failed for {key}")
    prior[key[1]]=expected[2]
if set(reference)!=seen or len(seen)!=90:
    raise ValueError("Monthly key mismatch")
print("All 90 keys, sales, advertising, contribution and month-over-month changes match.")
