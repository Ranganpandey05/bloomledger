-- Count calendar days, including those with zero dispatch for a given SKU.
CREATE OR REPLACE VIEW atlas.v_recent_window AS
SELECT min(day) AS window_start, max(day) AS as_of, count(*)::integer AS days_observed
FROM (SELECT day FROM atlas.dim_date ORDER BY day DESC LIMIT 28) recent;

-- Join one stock snapshot to one aggregated dispatch row per SKU.
CREATE OR REPLACE VIEW atlas.v_stock_cover AS
WITH velocity AS (
    SELECT sku, sum(units) AS dispatched
    FROM atlas.fact_daily CROSS JOIN atlas.v_recent_window
    WHERE day BETWEEN window_start AND as_of
    GROUP BY sku
)
SELECT w.*, p.*, coalesce(v.dispatched, 0) AS dispatched,
       round(coalesce(v.dispatched, 0)::numeric / days_observed, 3) AS daily_units,
       round(stock::numeric * days_observed / nullif(dispatched, 0), 2) AS cover_days,
       greatest(0, ceil(coalesce(dispatched, 0)::numeric * lead_days / days_observed)
                   - stock) AS shortfall_units,
       CASE WHEN coalesce(dispatched, 0) = 0 THEN 'No dispatch'
            WHEN stock::numeric * days_observed < dispatched::numeric * lead_days
            THEN 'Below lead time' ELSE 'Covered' END AS stock_status
FROM atlas.dim_product p
CROSS JOIN atlas.v_recent_window w
LEFT JOIN velocity v USING (sku);

-- Channel economics exclude the stock snapshot, which is shared across channels.
CREATE OR REPLACE VIEW atlas.v_channel_economics AS
WITH recent AS (
    SELECT sku, channel, sum(units) AS units, sum(revenue) AS revenue,
           sum(cost) AS cost, sum(ad_spend) AS ad_spend
    FROM atlas.fact_daily CROSS JOIN atlas.v_recent_window
    WHERE day BETWEEN window_start AND as_of
    GROUP BY sku, channel
)
SELECT w.*, r.*, revenue - cost AS before_ads, revenue - cost - ad_spend AS cm2,
       round((revenue - cost) / nullif(units, 0), 2) AS before_ads_per_unit,
       round((revenue - cost - ad_spend) / nullif(units, 0), 2) AS cm2_per_unit
FROM recent r CROSS JOIN atlas.v_recent_window w;
