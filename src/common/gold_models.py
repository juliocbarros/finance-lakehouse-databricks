"""Gold layer: model registry, SQL rendering and data tests.

Each model is a SELECT statement in src/gold/sql/<order>_<name>.sql. The notebook renders the
parameters below, materializes the result as finance_lake.gold.<name> and then runs the data tests.
Pure Python (no Spark) so that rendering and test generation are unit tested in CI.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# Calendar coverage of the card fraud dataset (Sparkov simulation: 2019-01-01 to 2020-12-31)
CALENDAR_START = "2019-01-01"
CALENDAR_END = "2020-12-31"

# --- Fraud rules (ADR-005) ---------------------------------------------------------------------------
# A transparent, rule-based baseline: every rule is a flag on fact_card_transaction and an alert is
# raised when at least ALERT_MIN_RULES rules fire. BI measures alert precision and fraud capture.
HIGH_AMOUNT_THRESHOLD = 500        # USD
NIGHT_HOURS = (22, 23, 0, 1, 2, 3)
VELOCITY_WINDOW_SECONDS = 86_400   # 24 h
VELOCITY_THRESHOLD = 10            # transactions on the same card in the window (current one included)
SPIKE_RATIO = 5                    # amount / average of the card's previous transactions
SPIKE_MIN_HISTORY = 5              # previous transactions needed before the spike rule applies
ALERT_MIN_RULES = 2

_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")


def render_params(catalog: str) -> dict[str, str]:
    return {
        "catalog": catalog,
        "calendar_start": CALENDAR_START,
        "calendar_end": CALENDAR_END,
        "high_amount_threshold": str(HIGH_AMOUNT_THRESHOLD),
        "night_hours": ", ".join(str(h) for h in NIGHT_HOURS),
        "velocity_window_seconds": str(VELOCITY_WINDOW_SECONDS),
        "velocity_threshold": str(VELOCITY_THRESHOLD),
        "spike_ratio": str(SPIKE_RATIO),
        "spike_min_history": str(SPIKE_MIN_HISTORY),
        "alert_min_rules": str(ALERT_MIN_RULES),
    }


def render_sql(template: str, catalog: str) -> str:
    params = render_params(catalog)
    missing = sorted(set(_PLACEHOLDER.findall(template)) - set(params))
    if missing:
        raise KeyError(f"Unknown SQL placeholders: {missing}")
    return _PLACEHOLDER.sub(lambda m: params[m.group(1)], template)


@dataclass(frozen=True)
class ForeignKey:
    column: str
    ref_table: str   # gold table name
    ref_column: str


@dataclass(frozen=True)
class GoldModel:
    name: str
    primary_key: tuple[str, ...]
    description: str
    foreign_keys: tuple[ForeignKey, ...] = ()
    not_null: tuple[str, ...] = ()
    # Business-rule assertions: SQL returning the number of offending rows (must be 0).
    # {table} = this table, {catalog} = the catalog.
    assertions: dict[str, str] = field(default_factory=dict)

    @property
    def kind(self) -> str:
        return "dimension" if self.name.startswith("dim_") else "fact"


def FK(column: str, ref_table: str, ref_column: str | None = None) -> ForeignKey:  # noqa: N802
    return ForeignKey(column, ref_table, ref_column or column)


DATE = "dim_date"

MODELS: list[GoldModel] = [
    # ---------------------------------------------------------------- dimensions
    GoldModel("dim_date", ("date_key",), "Calendar 2019-2020"),
    GoldModel("dim_hour", ("hour",), "Hours of the day with day part and night-window flag"),
    GoldModel("dim_category", ("category",), "Merchant categories with channel (online / in-person)"),
    GoldModel("dim_merchant", ("merchant_name",), "Merchants with primary category and activity"),
    GoldModel(
        "dim_cardholder", ("card_id",), "Cardholders (one card each) with demographics and activity",
        not_null=("gender", "state"),
    ),
    # ---------------------------------------------------------------- card fraud
    GoldModel(
        "fact_card_transaction", ("transaction_id",),
        "Card transactions with behavioral features, rule flags and fraud label",
        (FK("card_id", "dim_cardholder"), FK("merchant_name", "dim_merchant"), FK("category", "dim_category"),
         FK("transaction_date_key", DATE, "date_key"), FK("transaction_hour", "dim_hour", "hour")),
        not_null=("card_id", "transaction_at", "amount", "is_fraud"),
        assertions={
            # joins must not add nor drop rows
            "row_count_matches_silver":
                "SELECT abs((SELECT count(*) FROM {table})"
                " - (SELECT count(*) FROM {catalog}.silver.card_transaction))",
            "amount_positive": "SELECT count(*) FROM {table} WHERE amount <= 0",
            "alert_matches_rule_count":
                "SELECT count(*) FROM {table} WHERE is_alert <> (rules_triggered >= " + str(ALERT_MIN_RULES) + ")",
            "first_transaction_has_no_history":
                "SELECT count(*) FROM {table} WHERE card_transaction_seq = 1"
                " AND (seconds_since_previous IS NOT NULL OR previous_avg_amount IS NOT NULL)",
        },
    ),
    GoldModel(
        "fact_fraud_daily", ("fraud_daily_key",),
        "Daily fraud summary per category: volume, losses, alerts and rule performance",
        (FK("date_key", DATE), FK("category", "dim_category")),
        assertions={
            "totals_match_transactions":
                "SELECT abs((SELECT sum(transactions) FROM {table})"
                " - (SELECT count(*) FROM {catalog}.gold.fact_card_transaction))",
            "fraud_not_above_total": "SELECT count(*) FROM {table} WHERE fraud_transactions > transactions",
        },
    ),
]

MODELS_BY_NAME = {m.name: m for m in MODELS}


def sql_files(sql_dir: Path) -> dict[str, Path]:
    """Map model name -> SQL file ('10_fact_card_transaction.sql' -> 'fact_card_transaction'), in build order."""
    files = sorted(sql_dir.glob("[0-9][0-9]_*.sql"))
    return {f.stem.split("_", 1)[1]: f for f in files}


# --------------------------------------------------------------------------------------- data tests
@dataclass(frozen=True)
class DataTest:
    model: str
    name: str
    sql: str  # returns one row with one column: number of failing rows


def build_tests(model: GoldModel, catalog: str) -> list[DataTest]:
    table = f"{catalog}.gold.{model.name}"
    pk = ", ".join(model.primary_key)
    tests = [
        DataTest(model.name, "primary_key_unique",
                 f"SELECT count(*) FROM (SELECT {pk} FROM {table} GROUP BY {pk} HAVING count(*) > 1)"),
    ]
    for col in model.primary_key + model.not_null:
        tests.append(DataTest(model.name, f"not_null:{col}", f"SELECT count(*) FROM {table} WHERE {col} IS NULL"))
    for fk in model.foreign_keys:
        ref = f"{catalog}.gold.{fk.ref_table}"
        tests.append(DataTest(
            model.name, f"relationship:{fk.column}->{fk.ref_table}",
            f"SELECT count(*) FROM {table} t LEFT ANTI JOIN {ref} r ON t.{fk.column} = r.{fk.ref_column}"
            f" WHERE t.{fk.column} IS NOT NULL",
        ))
    for name, sql in model.assertions.items():
        tests.append(DataTest(model.name, f"assert:{name}", sql.format(table=table, catalog=catalog)))
    return tests
