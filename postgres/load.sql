-- Run psql -X -f postgres/load.sql from the repository root.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL datestyle = 'ISO, YMD';
SET LOCAL search_path = pg_catalog, pg_temp;
-- Serialize competing loads. Readers retain the preceding snapshot until commit.
SELECT pg_advisory_xact_lock(11211, 7405);

CREATE TEMP TABLE imported_catalog (
    sku text PRIMARY KEY CHECK (sku <> '' AND sku = btrim(sku)),
    product text NOT NULL CHECK (btrim(product) <> ''),
    category text NOT NULL CHECK (btrim(category) <> ''),
    stock integer NOT NULL CHECK (stock >= 0),
    lead_days integer NOT NULL CHECK (lead_days >= 0)
) ON COMMIT DROP;

CREATE TEMP TABLE imported_daily (
    date text NOT NULL CHECK (date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'),
    sku text NOT NULL REFERENCES imported_catalog,
    channel text NOT NULL CHECK (channel <> '' AND channel = btrim(channel)),
    units integer NOT NULL CHECK (units >= 0),
    revenue numeric NOT NULL CHECK (revenue >= 0 AND revenue < 'Infinity'::numeric),
    cost numeric NOT NULL CHECK (cost >= 0 AND cost < 'Infinity'::numeric),
    ad_spend numeric NOT NULL CHECK (ad_spend >= 0 AND ad_spend < 'Infinity'::numeric),
    PRIMARY KEY (date, sku, channel)
) ON COMMIT DROP;

\copy imported_catalog FROM 'data/catalog.csv' WITH (FORMAT csv, HEADER MATCH, ENCODING 'UTF8')
\copy imported_daily FROM 'data/daily.csv' WITH (FORMAT csv, HEADER MATCH, ENCODING 'UTF8')

-- Sparse product/channel combinations are normal. A missing entire day is not.
DO $checks$
DECLARE
    span integer;
    observed integer;
BEGIN
    SELECT max(date::date) - min(date::date) + 1, count(DISTINCT date)
    INTO span, observed FROM imported_daily;
    IF observed = 0 THEN
        RAISE EXCEPTION 'Refusing an empty daily snapshot';
    ELSIF observed <> span THEN
        RAISE EXCEPTION 'Expected % calendar dates, received %', span, observed;
    END IF;
END
$checks$;

CREATE SCHEMA IF NOT EXISTS atlas;
CREATE TABLE IF NOT EXISTS atlas.dim_product (
    sku text PRIMARY KEY,
    product text NOT NULL,
    category text NOT NULL,
    stock integer NOT NULL CHECK (stock >= 0),
    lead_days integer NOT NULL CHECK (lead_days >= 0)
);
CREATE TABLE IF NOT EXISTS atlas.dim_channel (channel text PRIMARY KEY);
CREATE TABLE IF NOT EXISTS atlas.dim_date (
    day date PRIMARY KEY,
    week_start date NOT NULL,
    month_start date NOT NULL,
    iso_weekday smallint NOT NULL CHECK (iso_weekday BETWEEN 1 AND 7)
);
CREATE TABLE IF NOT EXISTS atlas.fact_daily (
    day date REFERENCES atlas.dim_date,
    sku text REFERENCES atlas.dim_product,
    channel text REFERENCES atlas.dim_channel,
    units integer NOT NULL CHECK (units >= 0),
    revenue numeric NOT NULL CHECK (revenue >= 0 AND revenue < 'Infinity'::numeric),
    cost numeric NOT NULL CHECK (cost >= 0 AND cost < 'Infinity'::numeric),
    ad_spend numeric NOT NULL CHECK (ad_spend >= 0 AND ad_spend < 'Infinity'::numeric),
    PRIMARY KEY (day, sku, channel)
);

-- The files are authoritative full snapshots. Preserve relation IDs and grants.
DELETE FROM atlas.fact_daily;
DELETE FROM atlas.dim_date;
DELETE FROM atlas.dim_channel;
DELETE FROM atlas.dim_product;
INSERT INTO atlas.dim_product SELECT * FROM imported_catalog;
INSERT INTO atlas.dim_channel SELECT DISTINCT channel FROM imported_daily;
INSERT INTO atlas.dim_date
SELECT day, day - (extract(isodow FROM day)::integer - 1),
       date_trunc('month', day::timestamp)::date, extract(isodow FROM day)
FROM (SELECT DISTINCT date::date AS day FROM imported_daily) days;
INSERT INTO atlas.fact_daily
SELECT date::date, sku, channel, units, revenue, cost, ad_spend
FROM imported_daily;
ANALYZE atlas.fact_daily;
ANALYZE atlas.dim_date;

\ir views.sql
\ir validate.sql
COMMIT;
