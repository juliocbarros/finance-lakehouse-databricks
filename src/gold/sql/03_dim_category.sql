-- Merchant categories. The source suffix tells the channel: *_net = online, *_pos = in-person (point of sale).
SELECT
    category,
    initcap(replace(regexp_replace(category, '_(net|pos)$', ''), '_', ' ')) AS category_group,
    CASE WHEN category LIKE '%\_net' THEN 'Online'
         WHEN category LIKE '%\_pos' THEN 'In-person'
         ELSE 'Unspecified' END                                         AS channel,
    initcap(replace(regexp_replace(category, '_(net|pos)$', ''), '_', ' '))
        || CASE WHEN category LIKE '%\_net' THEN ' (online)'
                WHEN category LIKE '%\_pos' THEN ' (in-person)'
                ELSE '' END                                             AS category_label
FROM (SELECT DISTINCT category FROM {catalog}.silver.card_transaction)
