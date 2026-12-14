"""Static checks of the AI/BI dashboard definition (the queries themselves were validated on the Gold tables)."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = ROOT / "dashboards" / "card_fraud_overview.lvdash.json"
GOLD_SQL = ROOT / "src" / "gold" / "sql"

spec = json.loads(DASHBOARD.read_text(encoding="utf-8"))
DATASETS = {d["name"]: d for d in spec["datasets"]}
WIDGETS = [item["widget"] for page in spec["pages"] for item in page["layout"]]
CHARTS = [w for w in WIDGETS if "spec" in w and not w["spec"]["widgetType"].startswith("filter")]
GOLD_TABLES = {p.stem.split("_", 1)[1] for p in GOLD_SQL.glob("[0-9][0-9]_*.sql")}


def encoded_field_names(encodings: dict) -> set[str]:
    names = set()
    for value in encodings.values():
        if isinstance(value, dict):
            if "fieldName" in value:
                names.add(value["fieldName"])
            for sub in value.get("fields", []):
                names.add(sub["fieldName"])
    return names


def test_json_is_generated_from_the_build_script(tmp_path):
    out = tmp_path / "d.json"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_dashboard.py"), str(out)], check=True,
                   capture_output=True)
    assert out.read_text(encoding="utf-8") == DASHBOARD.read_text(encoding="utf-8")


@pytest.mark.parametrize("name", sorted(DATASETS))
def test_datasets_use_bare_gold_tables_and_expose_filter_fields(name):
    sql = "".join(DATASETS[name]["queryLines"])
    assert "finance_lake" not in sql and "gold." not in sql  # catalog/schema come from the bundle
    tables = set(re.findall(r"(?:FROM|JOIN)\s+([a-z_]+)", sql))
    assert tables & GOLD_TABLES and tables - {"base"} <= GOLD_TABLES
    assert re.search(r"\bdate\b", sql) and re.search(r"\bchannel\b", sql)  # global filters apply everywhere


@pytest.mark.parametrize("widget", CHARTS, ids=lambda w: w["name"])
def test_widget_fields_match_encodings_and_measures_exist(widget):
    query = widget["queries"][0]["query"]
    ds = DATASETS[query["datasetName"]]
    selected = {f["name"] for f in query["fields"]}
    assert encoded_field_names(widget["spec"]["encodings"]) <= selected
    measures = {c["displayName"] for c in ds["columns"]}
    for f in query["fields"]:
        for used in re.findall(r"MEASURE\(`([^`]+)`\)", f["expression"]):
            assert used in measures, (widget["name"], used)


def test_widget_versions_and_layout_rows():
    versions = {"counter": 2, "table": 2, "bar": 3, "line": 3, "pie": 3}
    for w in CHARTS:
        assert w["spec"]["version"] == versions[w["spec"]["widgetType"]], w["name"]
    for page in spec["pages"]:
        assert page["layoutVersion"] == "GRID_V1"
        for item in page["layout"]:
            pos = item["position"]
            assert pos["x"] + pos["width"] <= 12, item["widget"]["name"]


def test_percent_measures_are_fractions():
    for ds in DATASETS.values():
        for col in ds["columns"]:
            if col["displayName"] in {"Fraud Rate", "Alert Precision", "Capture Rate", "Precision",
                                      "Dollar Capture Rate"}:
                assert "* 100" not in col["expression"]
