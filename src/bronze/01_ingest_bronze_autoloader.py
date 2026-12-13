# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Bronze — Incremental ingestion with Auto Loader
# MAGIC
# MAGIC Loads the raw CSV files from the landing volume into **Bronze Delta tables**, one per source table (per domain).
# MAGIC
# MAGIC | Aspect | Choice | Why |
# MAGIC |---|---|---|
# MAGIC | Engine | Auto Loader (`cloudFiles`) | Tracks processed files in a checkpoint → only **new** files are read on each run |
# MAGIC | Trigger | `availableNow` | Batch-style run that processes everything pending, then stops (cheap on serverless) |
# MAGIC | Types | All columns as **string** | Bronze keeps data exactly as received (e.g. 16-digit card numbers, ZIP codes with leading zeros). Typing happens in Silver |
# MAGIC | Schema drift | `rescue` mode | Unexpected columns go to `_rescued_data` instead of breaking the pipeline |
# MAGIC | Lineage | `_source_file`, `_file_modified_at`, `_ingested_at` | Every row can be traced back to its file and load time |
# MAGIC
# MAGIC **Source:** `/Volumes/finance_lake/landing/raw_files/<domain>/<CODE>/` → **Target:** `finance_lake.bronze.<domain>_<code>`

# COMMAND ----------

dbutils.widgets.text("catalog", "finance_lake", "Catalog")
dbutils.widgets.text("tables", "ALL", "Tables (ALL or comma-separated codes, e.g. CCTX)")

catalog = dbutils.widgets.get("catalog")
table_selection = dbutils.widgets.get("tables")

# COMMAND ----------

import os
import sys

# Make src/ importable (the notebook runs from src/bronze/)
sys.path.append(os.path.abspath(".."))

from common.config import (  # noqa: E402
    BRONZE_SCHEMA,
    CHECKPOINT_VOLUME,
    SOURCE_TABLES,
    bronze_table_name,
    checkpoint_path,
    landing_path,
    parse_table_selection,
)

codes = parse_table_selection(table_selection)
print(f"Tables to ingest ({len(codes)}): {', '.join(codes)}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Checkpoint volume
# MAGIC Auto Loader stores its checkpoint (processed files) and inferred schema here.

# COMMAND ----------

spark.sql(
    f"CREATE VOLUME IF NOT EXISTS {catalog}.{BRONZE_SCHEMA}.{CHECKPOINT_VOLUME} "
    "COMMENT 'Auto Loader checkpoints and schema locations for Bronze ingestion'"
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Ingestion

# COMMAND ----------

from pyspark.sql import functions as F  # noqa: E402


def ingest_table(code: str) -> dict:
    source = landing_path(code, catalog)
    checkpoint = checkpoint_path(code, catalog)
    target = bronze_table_name(code, catalog)

    stream = (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "csv")
        .option("cloudFiles.schemaLocation", f"{checkpoint}/_schema")
        .option("cloudFiles.inferColumnTypes", "false")
        .option("cloudFiles.schemaEvolutionMode", "rescue")
        .option("header", "true")
        .option("quote", '"')
        .option("escape", '"')
        .load(source)
        .withColumn("_source_file", F.col("_metadata.file_path"))
        .withColumn("_file_modified_at", F.col("_metadata.file_modification_time"))
        .withColumn("_ingested_at", F.current_timestamp())
    )

    query = (
        stream.writeStream.option("checkpointLocation", checkpoint)
        .trigger(availableNow=True)
        .toTable(target)
    )
    query.awaitTermination()

    # Rows written in this run (sum over micro-batches)
    rows_written = sum(int(p.get("numOutputRows", 0)) for p in query.recentProgress)

    meta = SOURCE_TABLES[code]
    spark.sql(f"COMMENT ON TABLE {target} IS 'Bronze · {meta.domain} · {meta.description}'")

    return {"table": target, "rows_written_this_run": rows_written}


results = []
for code in codes:
    print(f"→ {code} ...", end=" ")
    result = ingest_table(code)
    print(f"{result['rows_written_this_run']:,} new rows")
    results.append(result)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Load summary

# COMMAND ----------

summary = []
for r in results:
    stats = spark.sql(
        f"SELECT COUNT(*) AS total_rows, COUNT(DISTINCT _source_file) AS files FROM {r['table']}"
    ).first()
    summary.append((r["table"], r["rows_written_this_run"], stats["total_rows"], stats["files"]))

display(
    spark.createDataFrame(summary, "table string, rows_this_run long, total_rows long, files long")
    .orderBy("table")
)
