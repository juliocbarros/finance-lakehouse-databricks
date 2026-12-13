-- Databricks notebook source
-- MAGIC %md
-- MAGIC # 01 · Setup — Catalog, Schemas and Landing Volume
-- MAGIC
-- MAGIC Creates the Unity Catalog objects used by the Finance Lakehouse project.
-- MAGIC
-- MAGIC | Object  | Name                               | Purpose                                                  |
-- MAGIC |---------|------------------------------------|----------------------------------------------------------|
-- MAGIC | Catalog | `finance_lake`                     | Project boundary (all finance domains)                   |
-- MAGIC | Schema  | `finance_lake.landing`             | Raw files exactly as downloaded (Kaggle)                 |
-- MAGIC | Volume  | `finance_lake.landing.raw_files`   | CSV files: one folder per domain, one sub-folder per table |
-- MAGIC | Schema  | `finance_lake.bronze`              | Raw Delta tables + ingestion metadata                    |
-- MAGIC | Schema  | `finance_lake.silver`              | Cleaned, typed, deduplicated, PII minimized              |
-- MAGIC | Schema  | `finance_lake.gold`                | Star schemas for analytics / BI                          |
-- MAGIC
-- MAGIC **Idempotent:** safe to run multiple times (`IF NOT EXISTS`).
-- MAGIC
-- MAGIC > If your Free Edition workspace does not allow `CREATE CATALOG`, replace `finance_lake`
-- MAGIC > with the default catalog `workspace` throughout this notebook and set the bundle variable `catalog`.

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## 1. Catalog

-- COMMAND ----------

CREATE CATALOG IF NOT EXISTS finance_lake
COMMENT 'Finance Lakehouse — card fraud (first domain); credit risk, markets and corporate finance planned';

-- COMMAND ----------

USE CATALOG finance_lake;

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## 2. Schemas (medallion layers)

-- COMMAND ----------

CREATE SCHEMA IF NOT EXISTS landing
COMMENT 'Landing zone: raw source files stored in Unity Catalog volumes, untouched';

CREATE SCHEMA IF NOT EXISTS bronze
COMMENT 'Bronze layer: raw data as Delta tables, all columns as string, plus ingestion metadata';

CREATE SCHEMA IF NOT EXISTS silver
COMMENT 'Silver layer: cleaned, typed and deduplicated data with business-friendly names and PII minimized';

CREATE SCHEMA IF NOT EXISTS gold
COMMENT 'Gold layer: dimensional models (facts and dimensions) for analytics and BI';

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## 3. Landing volume

-- COMMAND ----------

CREATE VOLUME IF NOT EXISTS landing.raw_files
COMMENT 'Raw files from public datasets. Layout: /<domain>/<TABLE_CODE>/*.csv (e.g. /card_fraud/CCTX/)';

-- COMMAND ----------

-- MAGIC %md
-- MAGIC ## 4. Validation

-- COMMAND ----------

SHOW SCHEMAS IN finance_lake;

-- COMMAND ----------

SHOW VOLUMES IN finance_lake.landing;

-- COMMAND ----------

-- MAGIC %md
-- MAGIC Files are uploaded to: `/Volumes/finance_lake/landing/raw_files/card_fraud/CCTX/`
-- MAGIC
-- MAGIC See [`docs/data_upload.md`](../../docs/data_upload.md) for upload instructions.
