# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Gold — Star schema for card fraud analytics
# MAGIC
# MAGIC Every Gold table is a plain `SELECT` in [`src/gold/sql/`](sql/) (dbt-style: one model per file, numbered in build
# MAGIC order). This notebook renders the parameters, materializes each model as `finance_lake.gold.<model>` and then runs
# MAGIC the data tests declared in [`src/common/gold_models.py`](../common/gold_models.py):
# MAGIC
# MAGIC | Test | Rule |
# MAGIC |---|---|
# MAGIC | `primary_key_unique` / `not_null` | One row per key, no missing keys |
# MAGIC | `relationship` | Every foreign key exists in its dimension (or parent fact) |
# MAGIC | `assert` | Business rules, e.g. no row is lost or duplicated between Silver and Gold, alerts match the rule count |
# MAGIC
# MAGIC Any failing test fails the job. Fraud rule thresholds are parameters in `gold_models.py` (ADR-005).
# MAGIC Business questions answered by each table: [`docs/business_requirements.md`](../../docs/business_requirements.md).

# COMMAND ----------

dbutils.widgets.text("catalog", "finance_lake", "Catalog")
dbutils.widgets.text("models", "ALL", "Models (ALL or comma-separated names)")

catalog = dbutils.widgets.get("catalog")
selection = dbutils.widgets.get("models").strip()

# COMMAND ----------

import os
import sys
import time
from pathlib import Path

sys.path.append(os.path.abspath(".."))

from common.gold_models import ALERT_MIN_RULES, MODELS_BY_NAME, build_tests, render_sql, sql_files

files = sql_files(Path(os.path.abspath("sql")))
missing = set(MODELS_BY_NAME) ^ set(files)
if missing:
    raise ValueError(f"SQL files and model registry are out of sync: {sorted(missing)}")

selected = list(files) if selection.upper() == "ALL" else [m.strip() for m in selection.split(",") if m.strip()]
print(f"Alert threshold: {ALERT_MIN_RULES} rules · models: {len(selected)}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Build

# COMMAND ----------

built = []
for name in selected:
    model = MODELS_BY_NAME[name]
    target = f"{catalog}.gold.{name}"
    start = time.time()
    (
        spark.sql(render_sql(files[name].read_text(encoding="utf-8"), catalog))
        .write.mode("overwrite")
        .option("overwriteSchema", "true")
        .saveAsTable(target)
    )
    spark.sql(f"COMMENT ON TABLE {target} IS 'Gold · {model.kind} · {model.description}'")
    rows = spark.table(target).count()
    built.append((name, model.kind, rows, round(time.time() - start, 1)))
    print(f"✓ {target}: {rows:,} rows")

display(spark.createDataFrame(built, "model string, kind string, rows long, seconds double"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Data tests

# COMMAND ----------

results = []
for name in selected:
    for test in build_tests(MODELS_BY_NAME[name], catalog):
        failing = spark.sql(test.sql).first()[0]
        results.append((test.model, test.name, int(failing), "PASS" if failing == 0 else "FAIL"))

display(spark.createDataFrame(results, "model string, test string, failing_rows long, status string"))

failures = [r for r in results if r[3] == "FAIL"]
if failures:
    raise AssertionError(
        "Gold data tests failed:\n- " + "\n- ".join(f"{m} · {t}: {n:,} rows" for m, t, n, _ in failures)
    )
print(f"✅ Gold built: {len(built)} models, {len(results)} data tests passed.")
