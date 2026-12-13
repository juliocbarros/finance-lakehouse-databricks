# Silver data model

> Generated from [`src/common/silver_specs.py`](../src/common/silver_specs.py) by `scripts/generate_silver_docs.py`. Do not edit by hand.

All tables live in `finance_lake.silver`, carry the lineage columns `_source_file`, `_ingested_at` and `_silver_processed_at`, and are rebuilt from Bronze on every run. Rows that fail data quality rules are kept in `silver.dq_quarantine`.

## Tables

| Silver table | Source | Primary key | Columns | PII handling | Known duplicates |
|---|---|---|---|---|---|
| [`card_transaction`](#card_transaction) | `CCTX` (card_fraud) | `transaction_id` | 25 | 10 | 0 |

## card_transaction

PII minimized: card number hashed, names reduced to initials, street removed, ZIP to 3 digits, home coordinates rounded, birth date to year. Train/test files kept as dataset_split.

| Column | Type | Source | Rule |
|---|---|---|---|
| `transaction_id` 🔑 | string | `trans_num` |  |
| `transaction_at` | timestamp | `trans_date_trans_time` | parsed from `yyyy-MM-dd HH:mm:ss` |
| `card_id` | string | `cc_num` | 🔒 masked: sha-256 hash |
| `merchant_name` | string | `merchant` | `regexp_replace(value, '^fraud_', '')` |
| `category` | string | `category` |  |
| `amount` | decimal(12,2) | `amt` | `cast(round(CASE WHEN try_cast(value AS DECIMAL(28,10)) > 0 THEN try_cast(value AS DECIMAL(28,10)) END, 2) AS DECIMAL(12,2))` |
| `first_name_initial` | string | `first` | 🔒 masked: initial |
| `last_name_initial` | string | `last` | 🔒 masked: initial |
| `gender` | string | `gender` | `CASE upper(value) WHEN 'M' THEN 'M' WHEN 'F' THEN 'F' END` |
| `city` | string | `city` |  |
| `state` | string | `state` |  |
| `zip3` | string | `zip` | 🔒 masked: first 3 digits |
| `customer_lat` | double | `lat` | 🔒 masked: rounded to ~1 km |
| `customer_long` | double | `long` | 🔒 masked: rounded to ~1 km |
| `city_population` | int | `city_pop` |  |
| `job` | string | `job` |  |
| `birth_year` | int | `dob` | 🔒 masked: year only |
| `merchant_lat` | double | `merch_lat` |  |
| `merchant_long` | double | `merch_long` |  |
| `is_fraud` | boolean | `is_fraud` | `CASE value WHEN '1' THEN true WHEN '0' THEN false END` |
| `transaction_date` | derived | - | `to_date(`transaction_at`)` |
| `transaction_hour` | derived | - | `hour(`transaction_at`)` |
| `cardholder_age` | derived | - | `year(`transaction_at`) - `birth_year`` |
| `distance_km` | derived | - | `cast(round(2 * 6371 * asin(sqrt(power(sin(radians(`merchant_lat` - `customer_lat`) / 2), 2) + cos(radians(`customer_lat`)) * cos(radians(`merchant_lat`)) * power(sin(radians(`merchant_long` - `customer_long`) / 2), 2))), 2) AS DECIMAL(8,2))` |
| `dataset_split` | derived | - | `CASE WHEN `_source_file` LIKE '%fraudTest%' THEN 'test' ELSE 'train' END` |

Dropped (not carried to Silver): `_c0`, `street`, `unix_time`
