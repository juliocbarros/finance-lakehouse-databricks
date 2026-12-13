-- One row per card (the source issues one card per cardholder). Demographics come from the most recent
-- transaction; PII was already minimized in Silver (hashed card, initials, ZIP3, birth year).
SELECT
    card_id,
    max_by(first_name_initial, transaction_at) || ' ' || max_by(last_name_initial, transaction_at) AS cardholder_initials,
    max_by(gender, transaction_at)          AS gender,
    max_by(birth_year, transaction_at)      AS birth_year,
    CASE WHEN 2020 - max_by(birth_year, transaction_at) < 25 THEN '18-24'
         WHEN 2020 - max_by(birth_year, transaction_at) < 35 THEN '25-34'
         WHEN 2020 - max_by(birth_year, transaction_at) < 45 THEN '35-44'
         WHEN 2020 - max_by(birth_year, transaction_at) < 55 THEN '45-54'
         WHEN 2020 - max_by(birth_year, transaction_at) < 65 THEN '55-64'
         ELSE '65+' END                     AS age_band_2020,
    max_by(job, transaction_at)             AS job,
    max_by(city, transaction_at)            AS city,
    max_by(state, transaction_at)           AS state,
    max_by(zip3, transaction_at)            AS zip3,
    max_by(city_population, transaction_at) AS city_population,
    CASE WHEN max_by(city_population, transaction_at) < 10000 THEN 'Rural (<10k)'
         WHEN max_by(city_population, transaction_at) < 100000 THEN 'Town (10k-100k)'
         WHEN max_by(city_population, transaction_at) < 1000000 THEN 'City (100k-1M)'
         ELSE 'Metro (1M+)' END             AS city_size,
    max_by(customer_lat, transaction_at)    AS home_lat,
    max_by(customer_long, transaction_at)   AS home_long,
    min(transaction_at)                     AS first_transaction_at,
    max(transaction_at)                     AS last_transaction_at,
    count(*)                                AS transactions,
    max(CAST(is_fraud AS INT)) = 1          AS ever_defrauded
FROM {catalog}.silver.card_transaction
GROUP BY card_id
