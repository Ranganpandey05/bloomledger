-- Also runnable after a load with psql -X -f postgres/validate.sql.
\set ON_ERROR_STOP on
DO $checks$
BEGIN
    IF NOT EXISTS (SELECT FROM atlas.fact_daily) THEN
        RAISE EXCEPTION 'No dispatch facts';
    END IF;
    IF (SELECT count(*) FROM atlas.dim_product) <>
       (SELECT count(*) FROM atlas.v_stock_cover) THEN
        RAISE EXCEPTION 'Stock must appear once per SKU';
    END IF;
    IF EXISTS (
        SELECT sku, dispatched FROM atlas.v_stock_cover
        EXCEPT
        SELECT sku, coalesce(sum(units), 0)
        FROM atlas.dim_product
        LEFT JOIN atlas.v_channel_economics USING (sku)
        GROUP BY sku
    ) THEN
        RAISE EXCEPTION 'Dispatch counts disagree by SKU';
    END IF;
    IF EXISTS (
        SELECT sum(revenue) - sum(cost) - sum(ad_spend)
        FROM atlas.fact_daily
        WHERE day > (SELECT max(day) FROM atlas.fact_daily) - 28
        EXCEPT
        SELECT sum(cm2) FROM atlas.v_channel_economics
    ) THEN
        RAISE EXCEPTION 'Recent CM2 does not tie to source amounts';
    END IF;
END
$checks$;

SELECT min(day) AS first_day, max(day) AS last_day, count(*) AS fact_rows,
       count(DISTINCT sku) AS active_skus, count(DISTINCT channel) AS channels,
       sum(units) AS units, sum(revenue) AS revenue, sum(cost) AS cost,
       sum(ad_spend) AS ad_spend, sum(revenue - cost - ad_spend) AS cm2
FROM atlas.fact_daily;

SELECT sku, product, stock, lead_days, cover_days, shortfall_units
FROM atlas.v_stock_cover
WHERE stock_status = 'Below lead time'
ORDER BY shortfall_units DESC, sku;
