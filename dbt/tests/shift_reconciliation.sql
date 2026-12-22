-- Anchor on the last observed Sunday, then compare using actual dispatch dates.
with bounds as (
    select max(day) filter (where extract(isodow from day) = 7) as end_day
    from {{ source('atlas', 'dim_date') }}
    having max(day) filter (where extract(isodow from day) = 7) - min(day) >= 55
),
expected as (
    select sku, channel, end_day,
           sum(case when day <= end_day - 28 then units else 0 end) as prior_units,
           sum(case when day > end_day - 28 then units else 0 end) as current_units,
           sum(case when day <= end_day - 28 then revenue - cost - ad_spend else 0 end) as prior_cm2,
           sum(case when day > end_day - 28 then revenue - cost - ad_spend else 0 end) as current_cm2
    from {{ source('atlas', 'fact_daily') }}
    join bounds on day between end_day - 55 and end_day
    group by sku, channel, end_day
),
actual as (
    select sku, channel, current_end, prior_units, current_units, prior_cm2, current_cm2
    from {{ ref('mart_channel_shift') }}
)
(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)
