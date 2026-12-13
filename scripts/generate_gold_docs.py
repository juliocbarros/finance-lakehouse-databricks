"""Generate docs/gold_data_model.md from the Gold model registry and SQL files.

Usage:  python scripts/generate_gold_docs.py          # write the file
        python scripts/generate_gold_docs.py --check  # fail if the file is out of date (used in CI)
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from common.gold_models import ALERT_MIN_RULES, MODELS, build_tests, render_params, sql_files  # noqa: E402

OUTPUT = ROOT / "docs" / "gold_data_model.md"
FILES = sql_files(ROOT / "src" / "gold" / "sql")


def header_comment(name: str) -> str:
    lines = []
    for line in FILES[name].read_text(encoding="utf-8").splitlines():
        if not line.startswith("--"):
            break
        lines.append(line.lstrip("- ").strip())
    return " ".join(lines)


def render() -> str:
    out = [
        "# Gold data model",
        "",
        "> Generated from [`src/common/gold_models.py`](../src/common/gold_models.py) and "
        "[`src/gold/sql/`](../src/gold/sql/) by `scripts/generate_gold_docs.py`. Do not edit by hand.",
        "",
        "Star schema in `finance_lake.gold`, rebuilt on every run. "
        "Business questions per table: [business_requirements.md](business_requirements.md).",
        "",
        "## Relationships",
        "",
        "```mermaid",
        "erDiagram",
    ]
    for m in MODELS:
        for fk in m.foreign_keys:
            if fk.ref_table == "dim_date":
                continue
            out.append(f'    {fk.ref_table} ||--o{{ {m.name} : "{fk.column}"')
    out += ["```", "", "Every fact also joins `dim_date` through its `*_date_key` columns.", ""]

    total_tests = 0
    for kind, title in (("dimension", "Dimensions"), ("fact", "Facts")):
        out += [f"## {title}", "", "| Table | Grain / purpose | Primary key | Joins to | Data tests |",
                "|---|---|---|---|---|"]
        for m in MODELS:
            if m.kind != kind:
                continue
            tests = build_tests(m, "finance_lake")
            total_tests += len(tests)
            joins = ", ".join(sorted({f"`{fk.ref_table}`" for fk in m.foreign_keys})) or "-"
            sql_link = f"[`{m.name}`](../src/gold/sql/{FILES[m.name].name})"
            pk = ", ".join(m.primary_key)
            out.append(f"| {sql_link} | {header_comment(m.name)} | `{pk}` | {joins} | {len(tests)} |")
        out.append("")

    out += ["## Business-rule assertions", "", "| Table | Rule |", "|---|---|"]
    for m in MODELS:
        for name in m.assertions:
            out.append(f"| `{m.name}` | `{name}` |")
    params = render_params("finance_lake")
    out += ["", "## Fraud rule parameters", "",
            f"An alert (`is_alert`) is raised when at least **{ALERT_MIN_RULES}** rules fire (ADR-005).", "",
            "| Parameter | Value |", "|---|---|"]
    for key in ("high_amount_threshold", "night_hours", "velocity_window_seconds", "velocity_threshold",
                "spike_ratio", "spike_min_history", "alert_min_rules"):
        out.append(f"| `{key}` | {params[key]} |")
    out += ["", f"**{total_tests} data tests** run after every build; any failure fails the job.", ""]
    return "\n".join(out)


if __name__ == "__main__":
    content = render()
    if "--check" in sys.argv:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current.replace("\r\n", "\n") != content:
            sys.exit("docs/gold_data_model.md is out of date: run python scripts/generate_gold_docs.py")
        print("docs/gold_data_model.md is up to date")
    else:
        OUTPUT.write_text(content, encoding="utf-8", newline="\n")
        print(f"wrote {OUTPUT.relative_to(ROOT)}")
