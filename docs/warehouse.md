# Stockroom Atlas warehouse

**Which products may run out before the next delivery, and which sales channels shipped more units while earning less?** PostgreSQL answers the stock question from the latest dispatch data. dbt compares two four-week periods for each SKU and channel. Both use the same simulated CSV snapshots as the allocation exercise.

## Run locally

Start in the repository root with `data/catalog.csv` and `data/daily.csv` available. Use a dedicated demonstration database. Loading replaces all four tables' contents in schema `atlas` on each successful run. dbt writes to `atlas_reporting`.

### Option A · Docker Compose

Choose a local development password and put it in the current shell only. Keep the same password when restarting an existing Compose volume. Do not commit credentials or share rendered Compose configuration. The local service binds to 127.0.0.1 on port 55432 by default.

PowerShell

```powershell
$secret = Read-Host "Local database password" -AsSecureString
$env:DBT_ENV_SECRET_PGPASSWORD = [System.Net.NetworkCredential]::new("", $secret).Password
```

Bash

```bash
read -rs -p 'Local database password ' DBT_ENV_SECRET_PGPASSWORD
echo
export DBT_ENV_SECRET_PGPASSWORD
```

Run these commands in either shell. Compose mounts the two input directories read-only. The container supplies psql.

```sh
docker compose up -d --wait postgres
docker compose exec -T postgres psql -X -U atlas -d atlas -f postgres/load.sql
```

If your shell already sets PostgreSQL connection variables, check them against the supplied dbt profile before building. Compose uses database and user `atlas`. To change the local port, set `PGPORT` before starting Compose. After exploring the reports, `docker compose down` stops the service and keeps the named volume.

### Option B · Existing PostgreSQL 16+ instance

Set `PGHOST`, `PGPORT`, `PGUSER` and `PGDATABASE` for the local instance. The role needs permission to create schemas and temporary tables and maintain its own objects. Use psql's password prompt or your normal password file. For dbt, set `DBT_ENV_SECRET_PGPASSWORD` as above using that role's password.

```sh
psql -X -v ON_ERROR_STOP=1 -f postgres/load.sql
psql -X -f postgres/validate.sql
```

The loader includes validation automatically. The second command repeats it independently. The loader reads files from the client's working directory with `\copy`. Headers must match the named columns in order. Use UTF-8 CSV without a byte order mark.

### Build the reporting tables

Use an isolated Python environment with the PostgreSQL adapter installed. From the repository root, run the build twice to exercise both the initial and incremental paths.

```sh
python -m pip install "dbt-postgres>=1.8,<2"
dbt build --project-dir dbt --profiles-dir dbt
dbt build --project-dir dbt --profiles-dir dbt
```

Finish loading before starting dbt. Avoid concurrent refreshes. With unchanged files, the second build should insert zero rows into `fct_weekly`. Run `dbt build --full-refresh --project-dir dbt --profiles-dir dbt` after changing the structure of the incremental model. Close the local shell when finished to clear its password variable.

## Read the results

Open a SQL prompt with `docker compose exec postgres psql -X -U atlas -d atlas` or `psql -X` for the existing instance.

The supplied snapshots contain **36,457 daily rows**, **89,321 dispatched units** and **₹4,945,518 in CM2**. Expect 9,335 weekly rows. On 30 June 2026 the trailing average implies an SPF fluid shortfall of 198 units before replenishment. For the eight complete weeks ending 28 June, 30 of 125 SKU and channel pairs show higher volume and lower CM2 in the second half. These are checks against the supplied data and will change if you replace it.

```sql
-- Stock is pooled across channels. Count it once per SKU.
SELECT as_of, sku, product, stock, lead_days, cover_days, shortfall_units
FROM atlas.v_stock_cover
WHERE stock_status = 'Below lead time'
ORDER BY shortfall_units DESC, sku;

-- For the at-risk products, compare unit economics before and after advertising.
SELECT sku, channel, units, before_ads_per_unit, cm2_per_unit
FROM atlas.v_channel_economics
WHERE sku IN (
    SELECT sku FROM atlas.v_stock_cover WHERE shortfall_units > 0
)
ORDER BY sku, before_ads_per_unit DESC NULLS LAST, channel;

-- Which channels grew dispatches but lost contribution?
SELECT current_start, current_end, sku, product, channel,
       unit_change, cm2_change, current_ads
FROM atlas_reporting.mart_channel_shift
WHERE growth_with_lower_cm2
ORDER BY cm2_change, sku, channel
LIMIT 10;
```

| Relation | Grain | Interpretation |
|---|---|---|
| `atlas.fact_daily` | Day, SKU, channel | Units dispatched, revenue, costs before ads and ad spend in INR |
| `atlas.dim_product` | SKU | Product, category, current stock and supplier lead time |
| `atlas.dim_date`, `atlas.dim_channel` | Day or channel | Monday week starts, calendar month and channel names |
| `atlas.v_stock_cover` | SKU | Latest 28 calendar days, or all available days for shorter histories |
| `atlas.v_channel_economics` | Observed SKU and channel | Same trailing window, including ad spend on zero-dispatch rows |
| `atlas_reporting.fct_weekly` | Monday, SKU, channel | Every observed week, including incomplete boundary weeks |
| `atlas_reporting.mart_channel_shift` | SKU and channel observed in either period | Latest four full Monday–Sunday weeks compared with the preceding four |

**Interpretation limits.** The stock view divides current stock by mean daily dispatch. Shortfall is the positive difference between rounded-up lead-time demand and stock. This simple baseline uses no safety stock or inbound receipts. Actual demand may exceed dispatch when stock was constrained. A SKU with no dispatch has unknown cover and a separate status. CM2 equals revenue less cost and ad spend. Per-unit measures use totals divided by dispatched units and return null for a zero denominator. The growth flag describes a change in observed contribution. It cannot identify the causal effect of ads.

## What the checks protect

- The loader stages both files in a transaction. Invalid dates, duplicate keys, missing references, negative inputs, nonfinite amounts and empty or interrupted date ranges abort the load. Missing SKU/channel combinations count as zero. A missing whole day is treated as a feed error. Missing days at either boundary cannot be detected from the files alone.
- `postgres/validate.sql` checks snapshot grain, SKU dispatch totals and recent CM2 before commit. It prints full-history totals for comparison with the CSVs.
- The source files have no change timestamp. dbt scans the weekly aggregates and writes only new or changed keys. A cleanup statement removes disappeared keys in the same model transaction. This saves writes while allowing older corrections. It still reads the entire snapshot.
- The dbt tests compare each weekly row with an independent aggregation of daily facts and check both periods directly against the last observed Sunday. Fewer than eight complete weeks produce an empty comparison. A failed dbt test signals a reporting discrepancy and requires investigation before using the data. PostgreSQL loading and dbt building are separate transactions.
