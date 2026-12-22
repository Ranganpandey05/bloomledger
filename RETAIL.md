# BloomLedger · Personal care retail analytics

**Would you increase the ad budget for a channel whose sales grew 5.9%?**

In this fictional retail case, Market B brought in ₹61,804 more net sales in Q2 2026. After product costs, fees and shipping, only ₹17,410 of that increase remained. The channel spent an additional ₹1,59,737 on ads. Quarterly contribution after ads went from **+₹85,048 to −₹57,279**.

**[Open the live dashboard](https://ranganpandey05.github.io/bloomledger/retail.html)** · [One-page decision memo](reports/Decision-Memo.pdf) · [Weekly Excel review](reports/Weekly-Review.xlsx) · [Methods and limits](METHODS.md)

<img src="case.png" alt="Market B monthly contribution was positive from January to March and negative from April to June. The Q2 loss totaled 57,279 rupees." width="540">

## Explore the case

Download the repository as a ZIP, extract it and open **retail.html** in a browser. It runs offline with the results embedded. Open **BloomLedger.code-workspace** in VS Code to inspect or change the analysis.

| View | Try this | Decision |
|---|---|---|
| Overview | Select Market B and CM2 margin for three months | Test lower bids against a control before scaling spend. |
| Customers | Compare January 2025 with February 2026 | Exclude unfinished months when comparing six-month gross profit. |
| Delivery | Select Web and compare tier 3 payment methods | Test a prepaid offer. Measure contribution per eligible checkout. |
| Inventory | Filter to Urgent, then Sun | Compare 6.8 days of SPF fluid cover with a 14-day lead time. |

In [Weekly-Review.xlsx](reports/Weekly-Review.xlsx), select a Monday in Review B5 or a month in B21. Change the blue inputs on Prepaid. With 718 assumed switches at a 5% discount, the estimate swings from **−₹9,813** with no change in failed deliveries to **+₹2,374** with a five-point reduction. These are conditional estimates across the full sample. No campaign was run.

## Reproduce

Use Python 3.12 with SQLite window functions. The original retail workbook requires openpyxl. The full tests also use the Atlas requirements. Close the workbook and save any edited scenarios separately before rebuilding.

```sh
python -m pip install -r requirements.txt
python build.py
python -m unittest discover -s tests -v
```

For SQLite and CSV files alone, run `python build.py --data-only` using the standard library. The full database is generated locally in `.local/bloom.sqlite`. Run `python practice.py` for ten scored query challenges or `python practice.py --shell` to explore. Use `.tables`, `.schema sales` and `.quit`. End queries with a semicolon.

```sql
SELECT month, revenue, cm2 + spend AS before_ads, spend, cm2,
       ROUND(1.0 * attributed / NULLIF(spend,0), 2) AS paid_roas
FROM monthly
WHERE channel = 'Market B' AND month >= '2026-01'
ORDER BY month;
```

## How it works

1. [Python simulation and validation](src/simulate.py) create 72,179 input rows and quarantine 45 exceptions. All identities, products and channel names are fictional.
2. [SQLite views](sql/) calculate sales, campaign spend, retention, fulfilment and complete weeks over **72,134 orders, 25 products, five channels and 18 months**. Order totals and spend are aggregated separately before joining.
3. [Forecast evaluation](src/inventory.py) compares three moving averages on rolling validation windows, then evaluates June once. The selected 28-day model achieved **7.79% WAPE** on the held-out month. Four products fall below supplier lead time in the stock scenario.
4. [Build script](build.py) writes the CSVs, dashboard and Excel pack. The decision memo and chart are editorial snapshots of the supplied seed. Update those separately after changing assumptions.
5. [Tests](tests/test_project.py) reconcile revenue, spend, forecast results, stock balances, customer cohorts and initial workbook values.

This is an independent simulation with deliberately planted data problems and a spending shock. It contains no company records. Results illustrate analytical methods and proposed decisions. They do not measure the effect of any real intervention.
