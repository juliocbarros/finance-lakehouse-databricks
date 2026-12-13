-- Calendar dimension covering the full period of the card fraud dataset.
SELECT
    CAST(date_format(d, 'yyyyMMdd') AS INT) AS date_key,
    d                                       AS date,
    year(d)                                 AS year,
    quarter(d)                              AS quarter,
    month(d)                                AS month,
    date_format(d, 'MMMM')                  AS month_name,
    date_format(d, 'yyyy-MM')               AS year_month,
    weekofyear(d)                           AS week_of_year,
    dayofweek(d)                            AS day_of_week,
    date_format(d, 'EEEE')                  AS day_name,
    dayofweek(d) IN (1, 7)                  AS is_weekend
FROM (SELECT explode(sequence(DATE '{calendar_start}', DATE '{calendar_end}', INTERVAL 1 DAY)) AS d)
