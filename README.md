# Stockroom Atlas

[Local PySpark pipeline](cloud/atlas_spark.py) · [Reconciliation checks](cloud/verify_months.py) · [AWS architecture and setup](cloud/README.md)

The Spark pipeline reads the same two CSVs as the local analysis. Compare all 90 month and channel combinations with the SQLite export, including the first month where no prior contribution exists. The AWS section is a design exercise.

**500 units. Five channels. A supplier seven days late. Where should the stock go?**

[Open Rescue Room](https://ranganpandey05.github.io/bloomledger/) · [Explore the analysis notebook](notebooks/Business_review.ipynb) · [Power BI project](docs/powerbi.md) · [Original BloomLedger case](RETAIL.md)

Stockroom Atlas is a decision tool for retailers and distributors. Bring daily channel sales and a stock snapshot, compare ways to allocate scarce products, check whether growth is profitable, and export a plan. A fictional personal-care business with 72,134 accepted orders is built in. The demo uses no employer or customer records.

## Try a decision in 90 seconds

1. Open the [app](https://ranganpandey05.github.io/bloomledger/) or double-click **index.html** after downloading the repository. Set SPF fluid to 500 units, demand to 1.25×, a seven-day delay and a 30% channel minimum. These are the initial settings.
2. Compare the suggested quantities with a proportional split. Open **Try your own split** below the chart and edit units. Set a cost per unserved unit to see whether the ranking changes. Export the channel allocation to CSV.
3. Press **Use recorded stock**. There are only 189 units. The app warns that the proposed minimums are infeasible. **Inventory** ranks products by cover minus lead time. Select any product to run its own scenario.
4. Open **Business pulse** to check changes in sales, ads and contribution over equal periods. **Model review** shows a separate held-out Python study on the demo.

## Did the optimiser help?

In a June 17–30 replay, each SKU received 75% of its forecast volume, rounded down. The plans were frozen before the final fortnight. All faced identical subsequent dispatches. Unit contribution was estimated before the holdout, with fixed ad spend excluded from this allocation comparison.

| Allocation | Modelled contribution | Units served | Fill rate |
|---|---:|---:|---:|
| Optimised | ₹288,324 | 1,867 | 70.00% |
| Proportional | ₹279,089 | 1,888 | 70.79% |
| Equal | ₹236,932 | 1,707 | 64.00% |

**The trade-off was ₹9,234 more contribution for 21 fewer units served** using unrounded values. At roughly ₹440 per additional missed unit, the advantage disappears. A team with strict delivery commitments should check that penalty before changing a dispatch plan. These are simulated results, without an actual intervention.

## Run your own data

Select **Import data** and choose two UTF-8 comma-separated files with these exact headers. Examples are downloadable inside the app. The app reads local files in memory. Refresh to discard them. No backend, sign-in or external assets are required for the web app. Currency selection changes display only.

| File | Required columns | Row meaning |
|---|---|---|
| [daily.csv](data/daily.csv) | `date,sku,channel,units,revenue,cost,ad_spend` | One date × SKU × channel. Use YYYY-MM-DD, dispatched units, net sales, variable costs before advertising and allocated media spend. |
| [catalog.csv](data/catalog.csv) | `sku,product,category,stock,lead_days` | One SKU, its pooled closing stock and standard supplier lead time in days. |

Use common units and a single currency. Include matching product codes and complete daily history. Missing combinations count as zero. The warehouse additionally rejects gaps in whole dates. Allow 84 days for channel history and 140 for the full regression evaluation. Inputs are limited to 150,000 daily keys, 30 channels, 250 SKUs and 1,826 days. Use nonnegative amounts with at most two decimal places and whole units. Lead times are 1–90 days. The browser accepts 15 MB combined. Avoid personal data. Keep real business files outside this public repository. Never replace tracked demo files with confidential exports.

## Technical walkthrough

| Component | What it does |
|---|---|
| [React + TypeScript](web/) | Validates CSVs and runs a portable 400-draw planning simulation plus 400 separate evaluation draws. The browser uses 28-day channel rates and up to 84 days of margins. |
| [Pandas + NumPy](atlas/data.py) | Aggregates transactions into 36,457 product-channel days. Allocates daily advertising by order counts using largest-remainder rounding to preserve totals. |
| [Forecasting and optimisation](atlas/engine.py) | Selects a daily demand model, simulates correlated channels, optimises integer allocations and evaluates a blind replay. |
| [PostgreSQL + dbt](docs/warehouse.md) | Loads transactional snapshots into a star schema, checks reconciliations and updates weekly comparisons. |
| [Power BI](docs/powerbi.md) | Two report pages with 18 visuals, 18 DAX measures and Power Query sources. Desktop refresh required. |
| [Customer analysis](atlas/segments.py) | Clusters historical Web customers using scaled recency, frequency and monetary features. Reports subsequent repeat rates with intervals on the demo only. |
| [FastAPI](atlas/api.py) | Read-only local routes serve forecasts and scenarios. The public site runs independently. |
| [Excel](reports/Weekly-Review.xlsx) | Original simulated retailer’s weekly review and prepaid-offer sensitivity workbook. |

### Rebuild and test

Open **Stockroom-Atlas.code-workspace** in VS Code. The prebuilt HTML works immediately. For the development workflow, use Python 3.12 and Node 24 in the repository root. In PowerShell, use `npm.cmd` if script execution is restricted.

```sh
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS or Linux users can activate with source .venv/bin/activate
python -m pip install -r requirements.txt
python build.py
python -m atlas.data
python -m atlas.export
python -m atlas.segments
python -m pytest -q
npm ci --ignore-scripts
npm test
npm run build
```

If activation is unavailable, run `.venv\Scripts\python.exe` in place of `python` on Windows. Rebuilding replaces generated demo outputs. Save any Excel experiments separately first. The [notebook](notebooks/Business_review.ipynb) additionally uses Jupyter, Matplotlib and Seaborn. It includes saved results. The optional PostgreSQL and dbt workflow has [separate instructions](docs/warehouse.md). The SQL interview lab is still available with `python practice.py`.

### Local API and assumptions

Run `python -m uvicorn atlas.api:app --host 127.0.0.1 --port 8050`. Visit [local docs](http://127.0.0.1:8050/docs), [health](http://127.0.0.1:8050/health), [analysis](http://127.0.0.1:8050/api/analysis) or [a sample scenario](http://127.0.0.1:8050/api/scenario?sku=6&stock=500&surge=1.25&delay=7&floor=0.3). Set ATLAS_DATA_DIR to an external directory containing daily.csv and catalog.csv before starting for private data. Restart to refresh the cached snapshot. The API has no authentication and is intended for local use.

The Python engine compares seven-day and 28-day averages with ridge regression on lagged demand. Three rolling validation windows selected ridge at 8.91% WAPE. It scored 9.611% on the holdout, slightly behind the 28-day baseline at 9.599%. This is a single replay. [Evidence](reports/evidence.json) includes inputs to each replay decision.

The API splits pooled forecasts by channel mix and resamples seven-day blocks jointly. The solver reserves minimum shares of expected demand, then ranks additional units by expected contribution conditional on sale probability. It may hold stock. Infeasible floors are rationed proportionally. The [sample API scenario](reports/scenario.json) uses 1,000 planning and 1,000 independent evaluation draws. Browser estimates differ because they use simpler rates and fewer draws. Service minima constrain the allocation, not actual fulfilled demand.

Scope is one stock pool per SKU and one allocation until replenishment. Dispatches can understate unconstrained demand. The tool does not infer supplier reliability, expiry dates, physical transfer times or causal marketing effects from sales alone. Check these separately before issuing orders. Read [the original simulation assumptions](METHODS.md) for the underlying retail data.
