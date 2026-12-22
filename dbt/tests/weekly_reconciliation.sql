-- Recompute Mondays from raw dates, independently of the date dimension.
with expected as (
    select date_trunc('week', day::timestamp)::date as week_start, sku, channel,
           sum(units) as units, sum(revenue) as revenue, sum(cost) as cost,
           sum(ad_spend) as ad_spend, sum(revenue) - sum(cost) - sum(ad_spend) as cm2
    from {{ source('atlas', 'fact_daily') }}
    group by 1, 2, 3
),
actual as (
    select week_start, sku, channel, units, revenue, cost, ad_spend, cm2
    from {{ ref('fct_weekly') }}
)
(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)
