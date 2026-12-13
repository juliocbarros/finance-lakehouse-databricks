# Gold data model

> Generated from [`src/common/gold_models.py`](../src/common/gold_models.py) and [`src/gold/sql/`](../src/gold/sql/) by `scripts/generate_gold_docs.py`. Do not edit by hand.

Star schema in `finance_lake.gold`, rebuilt on every run. Business questions per table: [business_requirements.md](business_requirements.md).

## Relationships

```mermaid
erDiagram
    dim_cardholder ||--o{ fact_card_transaction : "card_id"
    dim_merchant ||--o{ fact_card_transaction : "merchant_name"
    dim_category ||--o{ fact_card_transaction : "category"
    dim_hour ||--o{ fact_card_transaction : "transaction_hour"
    dim_category ||--o{ fact_fraud_daily : "category"
```

Every fact also joins `dim_date` through its `*_date_key` columns.

## Dimensions

| Table | Grain / purpose | Primary key | Joins to | Data tests |
|---|---|---|---|---|
| [`dim_date`](../src/gold/sql/01_dim_date.sql) | Calendar dimension covering the full period of the card fraud dataset. | `date_key` | - | 2 |
| [`dim_hour`](../src/gold/sql/02_dim_hour.sql) | One row per hour of the day, with day part and the night window used by the fraud rules. | `hour` | - | 2 |
| [`dim_category`](../src/gold/sql/03_dim_category.sql) | Merchant categories. The source suffix tells the channel: *_net = online, *_pos = in-person (point of sale). | `category` | - | 2 |
| [`dim_merchant`](../src/gold/sql/04_dim_merchant.sql) | One row per merchant, with its most frequent category and activity window. A merchant name is not tied to a single location in the source (coordinates vary per transaction). | `merchant_name` | - | 2 |
| [`dim_cardholder`](../src/gold/sql/05_dim_cardholder.sql) | One row per card (the source issues one card per cardholder). Demographics come from the most recent transaction; PII was already minimized in Silver (hashed card, initials, ZIP3, birth year). | `card_id` | - | 4 |

## Facts

| Table | Grain / purpose | Primary key | Joins to | Data tests |
|---|---|---|---|---|
| [`fact_card_transaction`](../src/gold/sql/10_fact_card_transaction.sql) | One row per card transaction, with behavioral features computed per card over time (sequence, velocity, amount vs. history) and the rule-based fraud flags (ADR-005). Features only look at the card's PAST transactions, so they are valid for real-time scoring too. | `transaction_id` | `dim_cardholder`, `dim_category`, `dim_date`, `dim_hour`, `dim_merchant` | 15 |
| [`fact_fraud_daily`](../src/gold/sql/20_fact_fraud_daily.sql) | One row per day and category: volume, fraud losses and rule performance (confusion matrix counts). Pre-aggregated for fast trend visuals; detail stays in fact_card_transaction. | `fraud_daily_key` | `dim_category`, `dim_date` | 6 |

## Business-rule assertions

| Table | Rule |
|---|---|
| `fact_card_transaction` | `row_count_matches_silver` |
| `fact_card_transaction` | `amount_positive` |
| `fact_card_transaction` | `alert_matches_rule_count` |
| `fact_card_transaction` | `first_transaction_has_no_history` |
| `fact_fraud_daily` | `totals_match_transactions` |
| `fact_fraud_daily` | `fraud_not_above_total` |

## Fraud rule parameters

An alert (`is_alert`) is raised when at least **2** rules fire (ADR-005).

| Parameter | Value |
|---|---|
| `high_amount_threshold` | 500 |
| `night_hours` | 22, 23, 0, 1, 2, 3 |
| `velocity_window_seconds` | 86400 |
| `velocity_threshold` | 10 |
| `spike_ratio` | 5 |
| `spike_min_history` | 5 |
| `alert_min_rules` | 2 |

**33 data tests** run after every build; any failure fails the job.
