-- One row per hour of the day, with day part and the night window used by the fraud rules.
SELECT
    h                                                   AS hour,
    lpad(CAST(h AS STRING), 2, '0') || ':00'            AS hour_label,
    CASE WHEN h BETWEEN 0 AND 5 THEN 'Night'
         WHEN h BETWEEN 6 AND 11 THEN 'Morning'
         WHEN h BETWEEN 12 AND 17 THEN 'Afternoon'
         ELSE 'Evening' END                             AS day_part,
    h IN ({night_hours})                                AS is_night_window
FROM (SELECT explode(sequence(0, 23)) AS h)
