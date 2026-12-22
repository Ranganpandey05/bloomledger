CREATE TABLE products(sku INTEGER PRIMARY KEY, product TEXT UNIQUE, category TEXT,
    price INTEGER, unit_cost INTEGER, lead INTEGER);
CREATE TABLE orders(id INTEGER PRIMARY KEY, day TEXT, channel TEXT, customer INTEGER,
    sku INTEGER REFERENCES products, qty INTEGER, tier INTEGER, payment TEXT, campaign TEXT,
    status TEXT, gmv INTEGER, discount INTEGER, cogs INTEGER, freight INTEGER, fee INTEGER,
    payout INTEGER, promised INTEGER, elapsed INTEGER);
CREATE TABLE ads(day TEXT, channel TEXT, campaign TEXT, spend INTEGER,
    PRIMARY KEY(day,channel,campaign));
CREATE INDEX order_history ON orders(customer,day,id);
CREATE INDEX daily_channel ON orders(day,channel);
CREATE VIEW sales AS
SELECT *, CASE WHEN status='Kept' THEN gmv-discount ELSE 0 END AS revenue,
       payout-cogs AS contribution, status='Kept' AS kept, status='RTO' AS rto,
       (status!='RTO' AND elapsed<=promised) AS on_time
FROM orders;

CREATE VIEW purchases AS
SELECT *, ROW_NUMBER() OVER w AS purchase_no, MIN(day) OVER (PARTITION BY customer) AS first_day
FROM sales WHERE kept=1
WINDOW w AS (PARTITION BY customer ORDER BY day,id);
