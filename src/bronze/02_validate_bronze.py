# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Bronze — Reconciliation (landing ↔ Bronze)
# MAGIC
# MAGIC Quality gate that runs right after ingestion. The job **fails** if any check fails, so bad data never reaches Silver.
# MAGIC
# MAGIC | Check | Rule |
# MAGIC |---|---|
# MAGIC | Completeness | Every file in the landing volume was ingested (except documented exclusions) |
# MAGIC | No extras | Bronze holds no file that should not be there |
# MAGIC | Expected files | Every source file of the dataset is in the landing volume (e.g. both `fraudTrain.csv` and `fraudTest.csv`) |
# MAGIC | Row counts | Match the source row counts published with the dataset |
# MAGIC | Schema drift | No row rescues an unexpected column in `_rescued_data` (known cases are declared in `config.py`, ADR-007) |
# MAGIC
# MAGIC Rules live in [`src/common/quality.py`](../common/quality.py) and are unit tested in CI.

# COMMAND ----------

dbutils.widgets.text("catalog", "finance_lake", "Catalog")
catalog = dbutils.widgets.get("catalog")

# COMMAND ----------

import os
import sys

sys.path.append(os.path.abspath(".."))

from pyspark.sql import functions as F

from common.config import (
    EXCLUDED_FILES,
    EXPECTED_RESCUED_KEYS,
    EXPECTED_ROWS,
    SOURCE_FILES,
    SOURCE_TABLES,
    bronze_table_name,
    landing_path,
)
from common.quality import TableFacts, reconcile, unexpected_rescued_condition

# COMMAND ----------

results, all_issues = [], []

for code in sorted(SOURCE_TABLES):
    df = spark.table(bronze_table_name(code, catalog))

    agg = df.agg(
        F.count("*").alias("rows"),
        F.sum(F.col("_rescued_data").isNotNull().cast("int")).alias("rescued_any"),
        F.sum(F.expr(unexpected_rescued_condition(EXPECTED_RESCUED_KEYS.get(code, set()))).cast("int")).alias(
            "rescued"
        ),
    ).first()
    if agg["rescued_any"]:
        print(f"{code}: {agg['rescued_any']:,} row(s) with _rescued_data, {agg['rescued'] or 0:,} unexpected")
    bronze_files = {
        r.f.rsplit("/", 1)[-1] for r in df.select(F.col("_source_file").alias("f")).distinct().collect()
    }
    landing_files = {f.name for f in dbutils.fs.ls(landing_path(code, catalog)) if f.name.endswith(".csv")}

    facts = TableFacts(
        code=code,
        landing_files=landing_files,
        bronze_files=bronze_files,
        bronze_rows=agg["rows"],
        rescued_rows=agg["rescued"] or 0,
        expected_rows=EXPECTED_ROWS.get(code),
        excluded_files=EXCLUDED_FILES.get(code, set()),
        source_files=SOURCE_FILES.get(code, set()),
    )
    issues = reconcile(facts)
    all_issues.extend(issues)
    results.append((code, facts.bronze_rows, facts.expected_rows, len(bronze_files), "PASS" if not issues else "FAIL"))

display(
    spark.createDataFrame(results, "table string, bronze_rows long, expected_rows long, files long, status string")
)

# COMMAND ----------

if all_issues:
    raise AssertionError("Bronze reconciliation failed:\n- " + "\n- ".join(all_issues))

print(f"✅ Bronze reconciled: {len(results)} tables, {sum(r[1] for r in results):,} rows.")
