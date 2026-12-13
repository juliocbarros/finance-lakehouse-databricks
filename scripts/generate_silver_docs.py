"""Generate docs/silver_data_model.md from the Silver specs (single source of truth).

Usage:  python scripts/generate_silver_docs.py          # write the file
        python scripts/generate_silver_docs.py --check  # fail if the file is out of date (used in CI)
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from common.config import SOURCE_TABLES  # noqa: E402
from common.silver_specs import SPECS  # noqa: E402

OUTPUT = ROOT / "docs" / "silver_data_model.md"


def render() -> str:
    lines = [
        "# Silver data model",
        "",
        "> Generated from [`src/common/silver_specs.py`](../src/common/silver_specs.py) by "
        "`scripts/generate_silver_docs.py`. Do not edit by hand.",
        "",
        "All tables live in `finance_lake.silver`, carry the lineage columns `_source_file`, `_ingested_at` and "
        "`_silver_processed_at`, and are rebuilt from Bronze on every run. Rows that fail data quality rules "
        "are kept in `silver.dq_quarantine`.",
        "",
        "## Tables",
        "",
        "| Silver table | Source | Primary key | Columns | PII handling | Known duplicates |",
        "|---|---|---|---|---|---|",
    ]
    for s in sorted(SPECS, key=lambda x: x.entity):
        pii = sum(1 for c in s.columns if c.pii) + len(s.dropped)
        dups = "not checked" if s.expected_duplicates is None else f"{s.expected_duplicates:,}"
        lines.append(
            f"| [`{s.entity}`](#{s.entity}) | `{s.code}` ({SOURCE_TABLES[s.code].domain}) | "
            f"`{', '.join(s.primary_key)}` | "
            f"{len(s.targets)} | {pii if pii else '-'} | {dups} |"
        )

    for s in sorted(SPECS, key=lambda x: x.entity):
        lines += ["", f"## {s.entity}", ""]
        if s.notes:
            lines += [s.notes, ""]
        lines += ["| Column | Type | Source | Rule |", "|---|---|---|---|"]
        for c in s.columns:
            key = " 🔑" if c.target in s.primary_key else ""
            if c.pii:
                rule = f"🔒 masked: {c.pii}"
            elif c.fmt:
                rule = f"parsed from `{c.fmt}`"
            elif c.transform:
                rule = f"`{c.transform.format(c='value')}`"
            elif c.dtype.startswith("decimal"):
                rule = "rounded to 2 decimals"
            else:
                rule = ""
            lines.append(f"| `{c.target}`{key} | {c.dtype} | `{c.source}` | {rule} |")
        for name, expr in s.derived:
            lines.append(f"| `{name}` | derived | - | `{expr}` |")
        if s.dropped:
            lines += ["", f"Dropped (not carried to Silver): {', '.join(f'`{d}`' for d in s.dropped)}"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    content = render()
    if "--check" in sys.argv:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current.replace("\r\n", "\n") != content:
            sys.exit("docs/silver_data_model.md is out of date: run python scripts/generate_silver_docs.py")
        print("docs/silver_data_model.md is up to date")
    else:
        OUTPUT.write_text(content, encoding="utf-8", newline="\n")
        print(f"wrote {OUTPUT.relative_to(ROOT)}")
