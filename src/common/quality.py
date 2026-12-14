"""Reconciliation rules between the landing volume and Bronze tables.

Pure Python (no Spark) so the rules are unit tested in CI; the notebook only gathers the facts.
"""

from dataclasses import dataclass, field


@dataclass
class TableFacts:
    code: str
    landing_files: set[str]           # file names present in the landing volume
    bronze_files: set[str]            # file names referenced by _source_file in Bronze
    bronze_rows: int
    rescued_rows: int
    expected_rows: int | None = None  # known source row count (None when it varies between loads)
    excluded_files: set[str] = field(default_factory=set)
    source_files: set[str] = field(default_factory=set)  # files the dataset is published with


# Key that Auto Loader always adds to _rescued_data (the file the value came from): never drift by itself
RESCUED_FILE_PATH_KEY = "_file_path"


def unexpected_rescued_condition(expected_keys: set[str], column: str = "_rescued_data") -> str:
    """Spark SQL condition that is true when a row rescued a column that is NOT expected.

    _rescued_data is a JSON object {column: value, ..., "_file_path": ...}. Known keys are removed and the row
    only counts as schema drift if anything is left.
    """
    ignored = sorted(expected_keys | {RESCUED_FILE_PATH_KEY})
    keys_sql = ", ".join("'" + k.replace("'", "''") + "'" for k in ignored)
    return (
        f"{column} IS NOT NULL AND size(map_filter(from_json({column}, 'map<string,string>'), "
        f"(k, v) -> NOT array_contains(array({keys_sql}), k))) > 0"
    )


def reconcile(facts: TableFacts) -> list[str]:
    """Return a list of human-readable issues. Empty list = table is reconciled."""
    issues: list[str] = []
    expected_files = facts.landing_files - facts.excluded_files

    not_landed = facts.source_files - facts.landing_files
    if not_landed:
        issues.append(f"{facts.code}: source file(s) missing in the landing volume: {sorted(not_landed)}")

    missing = expected_files - facts.bronze_files
    if missing:
        issues.append(f"{facts.code}: {len(missing)} landed file(s) not ingested: {sorted(missing)}")

    unexpected = facts.bronze_files - expected_files
    if unexpected:
        issues.append(f"{facts.code}: file(s) in Bronze not expected: {sorted(unexpected)}")

    if facts.bronze_rows == 0:
        issues.append(f"{facts.code}: Bronze table is empty")

    if facts.expected_rows is not None and facts.bronze_rows != facts.expected_rows:
        issues.append(
            f"{facts.code}: row count {facts.bronze_rows:,} != expected {facts.expected_rows:,}"
        )

    if facts.rescued_rows > 0:
        issues.append(f"{facts.code}: {facts.rescued_rows:,} row(s) with schema drift (_rescued_data)")

    return issues
