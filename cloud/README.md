# Stockroom Atlas • HCLTech data engineering lab

**Interview summary.** I ran a local PySpark batch on two synthetic retail snapshots and used Spark SQL to reconcile the results with a PostgreSQL and dbt reporting model. I designed an AWS version and can explain where each validation belongs. The cloud design has not been provisioned or run on AWS.

## Run the local pipeline

Open this folder in VS Code. Use Python 3.12, a compatible JDK, JAVA_HOME pointing at that JDK, and PySpark 4.0.1. Only simulated Atlas data is included. These Windows commands use an isolated environment.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install pyspark==4.0.1
.\.venv\Scripts\python.exe atlas_spark.py
.\.venv\Scripts\python.exe verify_months.py
```

The script runs two local workers. The driver schedules transformations, the executors process partitions and wide operations such as grouping require a shuffle. The program reads the declared CSV schema, checks required values, tests key uniqueness, joins SKU attributes, groups 36,457 records into 90 calendar-month and channel rows and calculates month-over-month contribution changes with LAG. Collecting 90 output rows is acceptable for this small exercise. For a large table, write partitioned Parquet directly from the executors.

The output checks for 89,321 units, INR 33,933,565 sales, INR 21,083,638 variable costs, INR 7,904,409 advertising and INR 4,945,518 contribution after ads. The separate checker compares all 90 rows against the original SQLite report and checks their lag values. A missing previous period returns null. An observed zero remains zero.

## Proposed AWS version

| Stage | Design | Operational check |
|---|---|---|
| Ingestion | Write immutable CSV snapshots to an Amazon S3 raw prefix by source and batch ID. Record arrival time, file count and schema version in a manifest. | Wait for both catalogue and sales files. Reject duplicate batch IDs. |
| Transformation | Run a Glue job with the same key checks, type conversions and Spark SQL. Add batch ID and source metadata to each output. | Send bad keys to an isolated quarantine prefix. Stop publication on unknown SKUs, duplicate keys or unreconciled rupees. |
| Storage | Write validated Parquet into a versioned curated prefix partitioned by month. Publish a new version only after tests. | Preserve the previous published version so a failed run cannot replace it. Avoid one tiny partition per product. |
| Discovery | Register the curated schema and partition locations in the Glue Data Catalog. | Compare schema changes with the approved column contract. |
| Query | Use Athena for validation and occasional analysis. Evaluate a Redshift reporting mart if recurring BI concurrency justifies it. | Verify source and destination totals by batch and by channel. |
| Orchestration | Use Step Functions for readiness, transformation, validation, publishing and notification. Send operational metrics and failures to CloudWatch. | Retry transient errors with a cap. Keep invalid data blocked until corrected. |
| Access | Separate IAM roles for loading, transformation and reporting. Grant each role access only to the prefixes and operations it needs. | No credentials in source files. Preserve a record of access and audit changes. |

The Athena and catalog design follows [AWS documentation on Athena and Glue](https://docs.aws.amazon.com/athena/latest/ug/data-sources-glue.html). The lab uses standard Apache Spark locally. Adapting it to Glue would require a compatible runtime, S3 paths, managed job configuration and testing in the target account. See [AWS guidance on local Glue scripts](https://docs.aws.amazon.com/glue/latest/dg/aws-glue-programming-etl-libraries.html).

## Defend it in the interview

**Why a star schema?** The daily fact has one row per date, product and channel. Product, channel and date dimensions describe these keys. The stock balance is a snapshot at product grain. Joining it to sales and then summing all rows would inflate inventory.

**What happens on rerun?** Local PostgreSQL rebuilds the validated snapshot in a transaction. The weekly dbt model compares each key against its previous values and only writes differences. The Spark exercise rewrites two small local JSON reports. A cloud build needs explicit batch identity and atomic publication.

**Why PySpark if pandas is sufficient?** This data fits comfortably in memory. I used the Spark version to learn schema enforcement, distributed joins, grouping and window functions and to prove the results match another implementation. For this dataset alone, a smaller pipeline could be simpler to operate.

**How would you add generative AI?** Pass a small, validated aggregate to a summarisation step with a strict output structure. Check every number against SQL. Reject invented figures, keep the input and output version, and require a human review before sharing. This is a proposed extension.

**Learning order.** Draw the fact and dimension keys. Reproduce one monthly number. Explain the difference between ETL and ELT, labelling each step. Trace a failed snapshot through the AWS proposal. Then practise PySpark joins, a window function and an idempotent rerun. Avoid claiming production AWS experience until you have deployed and monitored a pipeline.
