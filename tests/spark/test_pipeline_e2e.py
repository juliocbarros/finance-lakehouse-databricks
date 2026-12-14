"""End-to-end Spark test: Kaggle-format CSV → Bronze → Silver → Gold, plus every Gold data test.

Runs locally on a tiny synthetic sample (tests/spark/sample_data.py) with the same code the Databricks job
runs. The Unity Catalog catalog is replaced by Spark's built-in `spark_catalog`.
Skipped when PySpark is not installed.
"""

from pathlib import Path

import pytest

pyspark = pytest.importorskip("pyspark")

from pyspark.sql import SparkSession  # noqa: E402
from pyspark.sql import functions as F  # noqa: E402

from common.config import EXPECTED_RESCUED_KEYS  # noqa: E402
from common.gold_models import MODELS_BY_NAME, build_tests, render_sql, sql_files  # noqa: E402
from common.quality import unexpected_rescued_condition  # noqa: E402
from common.silver_framework import SilverRunStats, schema_coverage_issues  # noqa: E402
from common.silver_runner import transform  # noqa: E402
from common.silver_specs import SPECS_BY_CODE  # noqa: E402

from sample_data import write_csv  # noqa: E402

CATALOG = "spark_catalog"
SQL_DIR = Path(__file__).resolve().parents[2] / "src" / "gold" / "sql"


@pytest.fixture(scope="module")
def spark(tmp_path_factory):
    warehouse = tmp_path_factory.mktemp("warehouse")
    session = (
        SparkSession.builder.master("local[1]").appName("finance-lakehouse-e2e")
        .config("spark.sql.ansi.enabled", "true").config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "1").config("spark.sql.warehouse.dir", str(warehouse))
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    yield session
    session.stop()


@pytest.fixture(scope="module")
def pipeline(spark, tmp_path_factory):
    landing = tmp_path_factory.mktemp("landing")
    landed_rows = write_csv(landing / "fraudTrain.csv", "train") + write_csv(landing / "fraudTest.csv", "test")

    # Bronze: same reader options as the Auto Loader notebook (all strings + lineage columns).
    # Like Auto Loader, the unnamed index column is left out of the schema and its value is rescued (ADR-007).
    bronze = (
        spark.read.option("header", "true").option("quote", '"').option("escape", '"')
        .csv(str(landing))
        .withColumn("_source_file", F.col("_metadata.file_path"))
        .withColumn("_file_modified_at", F.col("_metadata.file_modification_time"))
        .withColumn("_ingested_at", F.current_timestamp())
        .withColumn("_rescued_data", F.to_json(F.create_map(
            F.lit(""), F.col("_c0"), F.lit("_file_path"), F.col("_metadata.file_path"))))
        .drop("_c0")
    )

    spec = SPECS_BY_CODE["CCTX"]
    assert schema_coverage_issues(spec, bronze.columns) == []

    for schema in ("silver", "gold"):
        spark.sql(f"CREATE DATABASE IF NOT EXISTS {schema}")
    result = transform(bronze, spec)
    result.silver.write.mode("overwrite").saveAsTable(f"{CATALOG}.silver.{spec.entity}")

    files = sql_files(SQL_DIR)
    for name, path in files.items():
        spark.sql(render_sql(path.read_text(encoding="utf-8"), CATALOG)).write.mode("overwrite").saveAsTable(
            f"{CATALOG}.gold.{name}"
        )
    return {"landed_rows": landed_rows, "bronze": bronze, "result": result, "models": list(files)}


def test_silver_conserves_rows(pipeline, spark):
    silver_rows = spark.table(f"{CATALOG}.silver.card_transaction").count()
    stats = SilverRunStats(
        code="CCTX",
        bronze_rows=pipeline["bronze"].count(),
        quarantined_rows=pipeline["result"].quarantine.count(),
        duplicates_removed=pipeline["result"].valid_before_dedup.count() - silver_rows,
        silver_rows=silver_rows,
        expected_duplicates=0,
    )
    assert stats.check() == []
    assert pipeline["bronze"].count() == pipeline["landed_rows"]
    assert stats.quarantined_rows == 0


def test_silver_minimizes_pii_and_cleans_values(spark):
    row = spark.table(f"{CATALOG}.silver.card_transaction").filter("first_name_initial = 'S.'").first().asDict()
    assert len(row["card_id"]) == 64 and "630423337322" not in row["card_id"]
    assert row["last_name_initial"] == "G." and row["zip3"] == "991" and row["birth_year"] == 1978
    assert row["customer_lat"] == 48.89 and row["customer_long"] == -118.21
    assert not row["merchant_name"].startswith("fraud_")
    assert "street" not in row and "unix_time" not in row and "cc_num" not in row
    assert 0 <= row["distance_km"] < 200
    assert row["cardholder_age"] == row["transaction_at"].year - 1978


def test_bronze_gate_ignores_the_unnamed_index_but_catches_real_drift(spark, pipeline):
    condition = F.expr(unexpected_rescued_condition(EXPECTED_RESCUED_KEYS["CCTX"]))
    bronze = pipeline["bronze"]
    assert bronze.filter("_rescued_data IS NOT NULL").count() == bronze.count()
    assert bronze.filter(condition).count() == 0
    drifted = bronze.limit(3).withColumn("_rescued_data", F.lit('{"":"1","new_col":"x","_file_path":"f.csv"}'))
    assert drifted.filter(condition).count() == 3


def test_train_and_test_files_are_kept_as_split(spark):
    splits = {r.dataset_split for r in spark.table(f"{CATALOG}.silver.card_transaction").select("dataset_split")
              .distinct().collect()}
    assert splits == {"train", "test"}


def test_invalid_amount_is_quarantined(spark, pipeline):
    bad = pipeline["bronze"].limit(1).withColumn("amt", F.lit("-5.00")).withColumn("trans_num", F.lit("bad"))
    res = transform(bad, SPECS_BY_CODE["CCTX"])
    assert res.silver.count() == 0
    assert res.quarantine.first().dq_errors == ["invalid_value:amount"]


@pytest.mark.parametrize("model", list(MODELS_BY_NAME))
def test_gold_data_tests_pass(spark, pipeline, model):
    failures = {
        t.name: n for t in build_tests(MODELS_BY_NAME[model], CATALOG) if (n := spark.sql(t.sql).first()[0]) != 0
    }
    assert failures == {}


def test_fraud_burst_raises_alerts(spark, pipeline):
    fraud = spark.table(f"{CATALOG}.gold.fact_card_transaction").filter("is_fraud").collect()
    assert len(fraud) == 8  # one burst of 4 in each file (train and test)
    assert all(r.is_alert and r.rule_high_amount and r.rule_night_window for r in fraud)
    assert max(r.transactions_24h for r in fraud) >= 4


def test_behavioral_features_use_only_past_transactions(spark, pipeline):
    fact = spark.table(f"{CATALOG}.gold.fact_card_transaction")
    first = fact.filter("card_transaction_seq = 1")
    assert first.count() == fact.select("card_id").distinct().count()
    assert first.filter("previous_avg_amount IS NOT NULL OR seconds_since_previous IS NOT NULL").count() == 0
    second = fact.filter("card_transaction_seq = 2").first()
    prev = fact.filter(f"card_id = '{second.card_id}' AND card_transaction_seq = 1").first()
    assert second.previous_avg_amount == prev.amount


def test_daily_summary_reconciles_with_fact(spark, pipeline):
    daily = spark.table(f"{CATALOG}.gold.fact_fraud_daily").agg(
        F.sum("transactions").alias("t"), F.sum("fraud_transactions").alias("f"), F.sum("alerts").alias("a"),
        F.sum("true_positives").alias("tp"), F.sum("false_negatives").alias("fn"),
    ).first()
    fact = spark.table(f"{CATALOG}.gold.fact_card_transaction")
    assert daily.t == fact.count()
    assert daily.f == fact.filter("is_fraud").count() == daily.tp + daily.fn
    assert daily.a == fact.filter("is_alert").count()


def test_category_channel_comes_from_suffix(spark, pipeline):
    cats = {r.category: r.channel for r in spark.table(f"{CATALOG}.gold.dim_category").collect()}
    assert cats["shopping_net"] == "Online" and cats["grocery_pos"] == "In-person"
    assert cats["travel"] == "Unspecified"
