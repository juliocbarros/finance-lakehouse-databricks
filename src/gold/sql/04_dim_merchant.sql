-- One row per merchant, with its most frequent category and activity window.
-- A merchant name is not tied to a single location in the source (coordinates vary per transaction).
WITH by_category AS (
    SELECT merchant_name, category, count(*) AS n
    FROM {catalog}.silver.card_transaction
    GROUP BY merchant_name, category
)
SELECT
    m.merchant_name,
    c.primary_category,
    m.categories,
    m.first_transaction_at,
    m.last_transaction_at,
    m.transactions
FROM (
    SELECT
        merchant_name,
        count(DISTINCT category) AS categories,
        min(transaction_at)      AS first_transaction_at,
        max(transaction_at)      AS last_transaction_at,
        count(*)                 AS transactions
    FROM {catalog}.silver.card_transaction
    GROUP BY merchant_name
) m
JOIN (
    SELECT merchant_name, max_by(category, struct(n, category)) AS primary_category
    FROM by_category
    GROUP BY merchant_name
) c USING (merchant_name)
