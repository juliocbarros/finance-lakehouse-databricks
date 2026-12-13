-- One row per day and category: volume, fraud losses and rule performance (confusion matrix counts).
-- Pre-aggregated for fast trend visuals; detail stays in fact_card_transaction.
SELECT
    concat_ws('|', CAST(transaction_date_key AS STRING), category)           AS fraud_daily_key,
    transaction_date_key                                                      AS date_key,
    category,
    count(*)                                                                  AS transactions,
    CAST(sum(amount) AS DECIMAL(16,2))                                        AS amount,
    sum(CASE WHEN is_fraud THEN 1 ELSE 0 END)                                 AS fraud_transactions,
    CAST(coalesce(sum(CASE WHEN is_fraud THEN amount END), 0) AS DECIMAL(16,2)) AS fraud_amount,
    count(DISTINCT CASE WHEN is_fraud THEN card_id END)                       AS cards_defrauded,
    sum(CASE WHEN is_alert THEN 1 ELSE 0 END)                                 AS alerts,
    sum(CASE WHEN is_alert AND is_fraud THEN 1 ELSE 0 END)                    AS true_positives,
    sum(CASE WHEN is_alert AND NOT is_fraud THEN 1 ELSE 0 END)                AS false_positives,
    sum(CASE WHEN NOT is_alert AND is_fraud THEN 1 ELSE 0 END)                AS false_negatives,
    CAST(coalesce(sum(CASE WHEN is_alert AND is_fraud THEN amount END), 0) AS DECIMAL(16,2)) AS fraud_amount_caught
FROM {catalog}.gold.fact_card_transaction
GROUP BY transaction_date_key, category
