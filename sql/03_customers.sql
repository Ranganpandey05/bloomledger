-- Calendar retention. A person can be active in several months but counts once per cell.
CREATE VIEW cohorts AS
WITH observed AS (
  SELECT substr(first_day,1,7) AS cohort,customer,
    12*(strftime('%Y',day)-strftime('%Y',first_day))+
       strftime('%m',day)-strftime('%m',first_day) AS age, revenue-cogs AS gp
  FROM purchases
), sizes AS (
  SELECT cohort,COUNT(DISTINCT customer) AS buyers FROM observed GROUP BY cohort
), ages(age) AS (VALUES (0),(1),(2),(3),(4),(5),(6))
SELECT cohort,age,buyers,COUNT(DISTINCT customer) AS active,
       ROUND(1.0*COUNT(DISTINCT customer)/buyers,5) AS retention,
       ROUND(1.0*COALESCE(SUM(gp),0)/buyers,2) AS gp_per_buyer
FROM sizes CROSS JOIN ages LEFT JOIN observed USING(cohort,age)
WHERE date(cohort||'-01','+'||age||' months') <= (SELECT MAX(day) FROM orders)
GROUP BY cohort,age,buyers ORDER BY cohort,age;

CREATE VIEW second_purchase AS
SELECT a.product AS first_product,b.product AS second_product, COUNT(*) AS buyers,
       ROUND(AVG(julianday(y.day)-julianday(x.day)),1) AS mean_days
FROM purchases x JOIN purchases y ON x.customer=y.customer AND y.purchase_no=2
JOIN products a ON x.sku=a.sku JOIN products b ON y.sku=b.sku
WHERE x.purchase_no=1 GROUP BY 1,2 ORDER BY buyers DESC;
