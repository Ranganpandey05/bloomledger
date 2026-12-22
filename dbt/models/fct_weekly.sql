{{
    config(
        materialized='incremental',
        incremental_strategy='delete+insert',
        unique_key=['week_start', 'sku', 'channel'],
        indexes=[{'columns': ['week_start', 'sku', 'channel'], 'unique': true}],
        post_hook="delete from {{ this }} t where not exists (select 1 from {{ ref('stg_weekly') }} s where (s.week_start, s.sku, s.channel) = (t.week_start, t.sku, t.channel))"
    )
}}

-- No reliable update timestamp exists in the files. Compare all weeks so that
-- a corrected historical amount cannot slip past a last-loaded date filter.
select s.*
from {{ ref('stg_weekly') }} s
{% if is_incremental() %}
left join {{ this }} t using (week_start, sku, channel)
where t.week_start is null
   or (s.units, s.revenue, s.cost, s.ad_spend, s.cm2)
      is distinct from (t.units, t.revenue, t.cost, t.ad_spend, t.cm2)
{% endif %}
