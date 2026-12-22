-- Roll up both sides before joining. The ad table has two rows per day and channel.
CREATE VIEW daily AS
WITH o AS (
  SELECT day, channel, COUNT(*) AS orders, SUM(gmv) AS gross, SUM(discount) AS discounts,
         SUM(gmv-discount-revenue) AS reversals, SUM(revenue) AS revenue, SUM(kept) AS kept,
         SUM(cogs) AS cogs, SUM(freight) AS freight, SUM(fee) AS fees,
         SUM(contribution) AS before_ads, SUM(rto) AS rto, SUM(on_time) AS on_time,
         SUM(CASE WHEN campaign!='Organic' THEN revenue ELSE 0 END) AS attributed
  FROM sales GROUP BY day,channel
), a AS (
  SELECT day,channel,SUM(spend) AS spend FROM ads GROUP BY day,channel
), n AS (
  SELECT day,channel,COUNT(*) AS acquired FROM purchases WHERE purchase_no=1 GROUP BY day,channel
)
SELECT o.*,a.spend, COALESCE(n.acquired,0) AS acquired, before_ads-spend AS cm2
FROM o JOIN a USING(day,channel) LEFT JOIN n USING(day,channel);

CREATE VIEW monthly AS
SELECT substr(day,1,7) AS month, channel, SUM(orders) AS orders,SUM(gross) AS gross,
       SUM(discounts) AS discounts,SUM(reversals) AS reversals,SUM(kept) AS kept,
       SUM(revenue) AS revenue,SUM(spend) AS spend,SUM(attributed) AS attributed,
       SUM(acquired) AS acquired,SUM(cm2) AS cm2,SUM(rto) AS rto,SUM(on_time) AS on_time,
       SUM(freight) AS freight,SUM(fees) AS fees,SUM(cogs) AS cogs
FROM daily GROUP BY month,channel ORDER BY month,channel;

CREATE VIEW campaigns AS
WITH paid AS (
  SELECT day,channel,campaign,SUM(revenue) AS revenue, SUM(contribution) AS margin
  FROM sales WHERE campaign!='Organic' GROUP BY day,channel,campaign
)
SELECT substr(day,1,7) AS month,channel,campaign,SUM(spend) AS spend,
       SUM(COALESCE(revenue,0)) AS attributed, SUM(COALESCE(margin,0)-spend) AS after_ads,
       ROUND(1.0*SUM(COALESCE(revenue,0))/SUM(spend),3) AS roas
FROM ads LEFT JOIN paid USING(day,channel,campaign) GROUP BY month,channel,campaign;
