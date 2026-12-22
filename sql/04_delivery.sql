CREATE VIEW payments AS
SELECT channel,tier,payment,COUNT(*) AS orders,SUM(rto) AS failures,
       ROUND(AVG(rto),5) AS rate,SUM(rto*freight) AS failed_freight,
       ROUND(AVG(contribution),2) AS unit_cm, ROUND(AVG(gmv-discount),2) AS ticket,
       ROUND(AVG(kept),5) AS kept_share,
       ROUND(AVG(CASE WHEN kept THEN contribution END),2) AS kept_cm,
       ROUND(AVG(CASE WHEN rto THEN freight END),2) AS rto_cost,
       ROUND(AVG(CASE WHEN kept THEN gmv-discount END),2) AS kept_ticket
FROM sales GROUP BY channel,tier,payment ORDER BY channel,tier,payment;

CREATE VIEW weekly AS
SELECT date(day,'-'||((strftime('%w',day)+6)%7)||' days') AS monday,
       SUM(orders) AS orders,SUM(revenue) AS revenue,SUM(cm2) AS cm2,SUM(spend) AS spend,
       SUM(rto) AS failures,SUM(kept) AS kept,SUM(attributed) AS attributed,SUM(acquired) AS acquired
FROM daily GROUP BY monday HAVING COUNT(DISTINCT day)=7 ORDER BY monday;
