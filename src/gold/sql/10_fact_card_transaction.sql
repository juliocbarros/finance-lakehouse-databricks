-- One row per card transaction, with behavioral features computed per card over time
-- (sequence, velocity, amount vs. history) and the rule-based fraud flags (ADR-005).
-- Features only look at the card's PAST transactions, so they are valid for real-time scoring too.
WITH t AS (
    SELECT
        *,
        unix_timestamp(transaction_at) AS ts
    FROM {catalog}.silver.card_transaction
),
features AS (
    SELECT
        *,
        row_number() OVER w_seq                                         AS card_transaction_seq,
        ts - lag(ts) OVER w_seq                                         AS seconds_since_previous,
        avg(amount) OVER (PARTITION BY card_id ORDER BY ts, transaction_id
                          ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS previous_avg_amount,
        count(*) OVER (PARTITION BY card_id ORDER BY ts
                       RANGE BETWEEN {velocity_window_seconds} PRECEDING AND CURRENT ROW) AS transactions_24h,
        sum(amount) OVER (PARTITION BY card_id ORDER BY ts
                          RANGE BETWEEN {velocity_window_seconds} PRECEDING AND CURRENT ROW) AS amount_24h
    FROM t
    WINDOW w_seq AS (PARTITION BY card_id ORDER BY ts, transaction_id)
),
rules AS (
    SELECT
        *,
        amount >= {high_amount_threshold}                                AS rule_high_amount,
        transaction_hour IN ({night_hours})                              AS rule_night_window,
        transactions_24h >= {velocity_threshold}                         AS rule_high_velocity,
        coalesce(card_transaction_seq > {spike_min_history}
                 AND amount >= {spike_ratio} * previous_avg_amount, FALSE) AS rule_amount_spike
    FROM features
)
SELECT
    transaction_id,
    card_id,
    merchant_name,
    category,
    CAST(date_format(transaction_date, 'yyyyMMdd') AS INT)          AS transaction_date_key,
    transaction_hour,
    transaction_at,
    amount,
    is_fraud,
    dataset_split,
    cardholder_age,
    distance_km,
    card_transaction_seq,
    seconds_since_previous,
    CAST(round(previous_avg_amount, 2) AS DECIMAL(12,2))            AS previous_avg_amount,
    CAST(round(amount / nullif(previous_avg_amount, 0), 2) AS DECIMAL(12,2)) AS amount_to_previous_avg,
    CAST(transactions_24h AS INT)                                   AS transactions_24h,
    CAST(amount_24h AS DECIMAL(14,2))                               AS amount_24h,
    rule_high_amount,
    rule_night_window,
    rule_high_velocity,
    rule_amount_spike,
    CAST(rule_high_amount AS INT) + CAST(rule_night_window AS INT)
      + CAST(rule_high_velocity AS INT) + CAST(rule_amount_spike AS INT) AS rules_triggered,
    (CAST(rule_high_amount AS INT) + CAST(rule_night_window AS INT)
      + CAST(rule_high_velocity AS INT) + CAST(rule_amount_spike AS INT)) >= {alert_min_rules} AS is_alert
FROM rules
