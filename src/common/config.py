"""Project configuration: source datasets and Unity Catalog naming conventions.

The lakehouse is organized by **domain** (card fraud first; credit risk, markets and corporate finance later).
Every domain lands its raw files in its own folder of the landing volume and gets its own Bronze tables.

Pure Python (no Spark imports) so it can be unit tested in CI.
"""

from dataclasses import dataclass

DEFAULT_CATALOG = "finance_lake"
LANDING_SCHEMA = "landing"
LANDING_VOLUME = "raw_files"
BRONZE_SCHEMA = "bronze"
CHECKPOINT_VOLUME = "checkpoints"


@dataclass(frozen=True)
class SourceTable:
    code: str          # short code: landing sub-folder and Bronze table suffix
    domain: str        # business domain (card_fraud, credit_risk, markets, corporate_finance)
    entity: str        # business-friendly name, used from Silver onwards
    description: str
    source_url: str


SOURCE_TABLES: dict[str, SourceTable] = {
    t.code: t
    for t in [
        SourceTable(
            "CCTX",
            "card_fraud",
            "card_transaction",
            "Credit card authorizations labeled as fraud / legitimate (Sparkov simulation, 2 files)",
            "https://www.kaggle.com/datasets/kartik2112/fraud-detection",
        ),
    ]
}

# Source files per table. Train and test are loaded together: the split is kept as a column
# (dataset_split) so the future ML module can reuse it, while BI uses the full history (ADR-002).
SOURCE_FILES: dict[str, set[str]] = {"CCTX": {"fraudTrain.csv", "fraudTest.csv"}}

# Source row counts per table (sum over its files), checked by the Bronze reconciliation gate.
EXPECTED_ROWS: dict[str, int] = {"CCTX": 1_296_675 + 555_719}

# Files intentionally not loaded (none so far)
EXCLUDED_FILES: dict[str, set[str]] = {}

# Source columns that Auto Loader always routes to _rescued_data, and why (ADR-007).
# The Bronze gate ignores these keys and still fails on any OTHER rescued column (real schema drift).
# CCTX: the first CSV column has an empty header (pandas index exported by the dataset author). Auto Loader
# leaves it out of the inferred schema, so its value lands in _rescued_data on every row.
EXPECTED_RESCUED_KEYS: dict[str, set[str]] = {"CCTX": {"", "_c0"}}


def parse_table_selection(selection: str) -> list[str]:
    """Turn a widget value like 'ALL' or 'cctx' into a validated list of table codes."""
    value = (selection or "").strip()
    if value == "" or value.upper() == "ALL":
        return sorted(SOURCE_TABLES)
    codes = [c.strip().upper() for c in value.split(",") if c.strip()]
    unknown = [c for c in codes if c not in SOURCE_TABLES]
    if unknown:
        raise ValueError(f"Unknown table code(s): {', '.join(unknown)}")
    return list(dict.fromkeys(codes))  # dedupe, keep order


def bronze_table_name(code: str, catalog: str = DEFAULT_CATALOG) -> str:
    """Bronze mirrors the source, prefixed by domain: finance_lake.bronze.card_fraud_cctx"""
    table = SOURCE_TABLES[code.upper()]
    return f"{catalog}.{BRONZE_SCHEMA}.{table.domain}_{table.code.lower()}"


def landing_path(code: str, catalog: str = DEFAULT_CATALOG) -> str:
    table = SOURCE_TABLES[code.upper()]
    return f"/Volumes/{catalog}/{LANDING_SCHEMA}/{LANDING_VOLUME}/{table.domain}/{table.code}"


def checkpoint_path(code: str, catalog: str = DEFAULT_CATALOG) -> str:
    table = SOURCE_TABLES[code.upper()]
    return f"/Volumes/{catalog}/{BRONZE_SCHEMA}/{CHECKPOINT_VOLUME}/{table.domain}_{table.code.lower()}"
