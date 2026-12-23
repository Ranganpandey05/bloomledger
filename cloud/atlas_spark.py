"""Run with python atlas_spark.py. No AWS account or credentials required."""
from pathlib import Path
import json
import os
import sys

os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data"
def run(spark):
    schema = "date DATE, sku INT, channel STRING, units BIGINT, revenue BIGINT, cost BIGINT, ad_spend BIGINT"
    def source(name, schema):
        return (spark.read.option("header", True).option("enforceSchema",False)
                .option("mode","FAILFAST").schema(schema).csv((DATA/name).as_uri()))
    facts=source("daily.csv",schema)
    catalog=source("catalog.csv","sku INT, product STRING, category STRING, stock INT, lead_days INT")
    clean=facts.dropna().filter("units >= 0 AND revenue >= 0 AND cost >= 0 AND ad_spend >= 0")
    if facts.count()!=clean.count():
        raise ValueError("Missing or invalid daily value")
    if clean.groupBy("date","sku","channel").count().filter("count > 1").take(1):
        raise ValueError("Duplicate daily key")
    if catalog.groupBy("sku").count().filter("count > 1").take(1):
        raise ValueError("Non-unique product key")
    enriched=clean.join(catalog.select("sku","category"),"sku","left").cache()
    if enriched.where("category IS NULL").take(1):
        raise ValueError("Unmapped SKU")
    enriched.createOrReplaceTempView("atlas")
    monthly=spark.sql("""
      SELECT TRUNC(date,'month') AS month, channel, SUM(units) AS units,
             SUM(revenue) AS net_sales, SUM(cost) AS variable_cost,
             SUM(ad_spend) AS ads, SUM(revenue-cost-ad_spend) AS cm2
      FROM atlas GROUP BY TRUNC(date,'month'),channel
    """)
    w=Window.partitionBy("channel").orderBy("month")
    trends=monthly.withColumn("change_cm2",F.col("cm2")-F.lag("cm2").over(w))
    rows=[r.asDict() for r in trends.orderBy("month","channel").collect()]
    totals={k:sum(r[k] for r in rows) for k in ("units","net_sales","variable_cost","ads","cm2")}
    result=dict(daily_rows=enriched.count(),monthly_rows=len(rows),**totals)
    expected=dict(daily_rows=36457, monthly_rows=90, units=89321,net_sales=33933565,
                  variable_cost=21083638,ads=7904409,cm2=4945518)
    if result!=expected:
        raise ValueError(f"Demo reconciliation failed. Got {result}")
    print(json.dumps(result))
    with (ROOT/"monthly.json").open("w",encoding="utf-8") as output:
        json.dump(rows,output,default=str,indent=2)
    (ROOT/"checks.json").write_text(json.dumps(result,indent=2),encoding="utf-8")

if __name__=="__main__":
    session=(SparkSession.builder.master("local[2]").appName("AtlasReconciliation")
             .config("spark.ui.enabled","false").config("spark.sql.shuffle.partitions","4")
             .config("spark.driver.bindAddress","127.0.0.1").config("spark.ui.showConsoleProgress","false")
             .getOrCreate())
    session.sparkContext.setLogLevel("ERROR")
    try:
        run(session)
    finally:
        session.stop()
