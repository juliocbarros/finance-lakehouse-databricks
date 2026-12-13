"""Silver specifications: one TableSpec per source table.

Column names, types, formats and data quality decisions come from profiling the raw Kaggle files
(see docs/silver_data_model.md, generated from this module).
"""

from common.silver_framework import (
    BIRTH_YEAR_ISO,
    COARSE_COORD,
    ISO_DATETIME,
    MASK_HASH,
    MASK_INITIAL,
    MASK_ZIP3,
    Col,
    TableSpec,
)

D2 = "decimal(12,2)"

# Money must be strictly positive: zero / negative amounts are quarantined as invalid_value:amount
POSITIVE_MONEY = (
    "cast(round(CASE WHEN try_cast({c} AS DECIMAL(28,10)) > 0 THEN try_cast({c} AS DECIMAL(28,10)) END, 2)"
    " AS DECIMAL(12,2))"
)
FRAUD_FLAG = "CASE {c} WHEN '1' THEN true WHEN '0' THEN false END"
GENDER = "CASE upper({c}) WHEN 'M' THEN 'M' WHEN 'F' THEN 'F' END"
# Every merchant name in the source carries a synthetic 'fraud_' prefix (an artifact of the simulator)
MERCHANT_NAME = "regexp_replace({c}, '^fraud_', '')"

HAVERSINE_KM = (
    "cast(round(2 * 6371 * asin(sqrt("
    "power(sin(radians(`merchant_lat` - `customer_lat`) / 2), 2) + "
    "cos(radians(`customer_lat`)) * cos(radians(`merchant_lat`)) * "
    "power(sin(radians(`merchant_long` - `customer_long`) / 2), 2))), 2) AS DECIMAL(8,2))"
)

SPECS: list[TableSpec] = [
    # ------------------------------------------------------------------ card fraud domain
    TableSpec(
        code="CCTX",
        entity="card_transaction",
        primary_key=("transaction_id",),
        columns=(
            Col("trans_num", "transaction_id"),
            Col("trans_date_trans_time", "transaction_at", "timestamp", ISO_DATETIME),
            Col("cc_num", "card_id", transform=MASK_HASH, pii="sha-256 hash"),
            Col("merchant", "merchant_name", transform=MERCHANT_NAME),
            Col("category", "category"),
            Col("amt", "amount", D2, transform=POSITIVE_MONEY),
            Col("first", "first_name_initial", transform=MASK_INITIAL, pii="initial"),
            Col("last", "last_name_initial", transform=MASK_INITIAL, pii="initial"),
            Col("gender", "gender", transform=GENDER),
            Col("city", "city"),
            Col("state", "state"),
            Col("zip", "zip3", transform=MASK_ZIP3, pii="first 3 digits"),
            Col("lat", "customer_lat", "double", transform=COARSE_COORD, pii="rounded to ~1 km"),
            Col("long", "customer_long", "double", transform=COARSE_COORD, pii="rounded to ~1 km"),
            Col("city_pop", "city_population", "int"),
            Col("job", "job"),
            Col("dob", "birth_year", "int", transform=BIRTH_YEAR_ISO, pii="year only"),
            Col("merch_lat", "merchant_lat", "double"),
            Col("merch_long", "merchant_long", "double"),
            Col("is_fraud", "is_fraud", "boolean", transform=FRAUD_FLAG),
        ),
        # _c0: pandas index exported by the dataset author · street: PII not needed for analytics ·
        # unix_time: inconsistent with trans_date_trans_time in the source (ADR-003)
        dropped=("_c0", "street", "unix_time"),
        derived=(
            ("transaction_date", "to_date(`transaction_at`)"),
            ("transaction_hour", "hour(`transaction_at`)"),
            ("cardholder_age", "year(`transaction_at`) - `birth_year`"),
            ("distance_km", HAVERSINE_KM),
            ("dataset_split", "CASE WHEN `_source_file` LIKE '%fraudTest%' THEN 'test' ELSE 'train' END"),
        ),
        expected_duplicates=0,
        notes=(
            "PII minimized: card number hashed, names reduced to initials, street removed, ZIP to 3 digits, "
            "home coordinates rounded, birth date to year. Train/test files kept as dataset_split."
        ),
    ),
]

SPECS_BY_CODE: dict[str, TableSpec] = {s.code: s for s in SPECS}
