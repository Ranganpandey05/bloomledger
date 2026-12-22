-- Require eight complete weeks. Zero-fill absent weeks within each period
-- by summing against the shared calendar boundary, never by row offsets.
with complete_weeks as (
    select week_start
    from {{ source('atlas', 'dim_date') }}
    group by week_start
    having count(*) = 7
),
bounds as (
    select max(week_start) - 49 as prior_start,
           max(week_start) - 21 as current_start,
           max(week_start) + 6 as current_end
    from complete_weeks
    having count(*) >= 8
),
periods as (
    select
        w.sku, w.channel, b.prior_start, b.current_start, b.current_end,
        sum(case when week_start < current_start then units else 0 end) as prior_units,
        sum(case when week_start >= current_start then units else 0 end) as current_units,
        sum(case when week_start < current_start then cm2 else 0 end) as prior_cm2,
        sum(case when week_start >= current_start then cm2 else 0 end) as current_cm2,
        sum(case when week_start >= current_start then ad_spend else 0 end) as current_ads
    from {{ ref('fct_weekly') }} w
    join bounds b on w.week_start between b.prior_start and b.current_end
    group by w.sku, w.channel, b.prior_start, b.current_start, b.current_end
)
select
    p.*, d.product, d.category,
    current_units - prior_units as unit_change,
    current_cm2 - prior_cm2 as cm2_change,
    round(current_cm2 / nullif(current_units, 0), 2) as cm2_per_unit,
    round((current_cm2 + current_ads) / nullif(current_units, 0), 2) as before_ads_per_unit,
    current_units > prior_units and current_cm2 < prior_cm2 as growth_with_lower_cm2
from periods p
join {{ source('atlas', 'dim_product') }} d using (sku)
