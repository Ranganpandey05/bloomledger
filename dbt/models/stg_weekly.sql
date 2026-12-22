select
    d.week_start,
    f.sku,
    f.channel,
    sum(f.units) as units,
    sum(f.revenue) as revenue,
    sum(f.cost) as cost,
    sum(f.ad_spend) as ad_spend,
    sum(f.revenue - f.cost - f.ad_spend) as cm2
from {{ source('atlas', 'fact_daily') }} f
join {{ source('atlas', 'dim_date') }} d using (day)
group by d.week_start, f.sku, f.channel
