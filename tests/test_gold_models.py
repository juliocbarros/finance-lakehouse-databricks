import re
from pathlib import Path

import pytest

from common.gold_models import (
    ALERT_MIN_RULES,
    MODELS,
    MODELS_BY_NAME,
    build_tests,
    render_params,
    render_sql,
    sql_files,
)

SQL_DIR = Path(__file__).resolve().parents[1] / "src" / "gold" / "sql"
FILES = sql_files(SQL_DIR)
BUILD_ORDER = list(FILES)


def test_every_sql_file_has_a_registered_model_and_vice_versa():
    assert set(FILES) == set(MODELS_BY_NAME)


def test_dimensions_are_built_before_facts():
    kinds = [MODELS_BY_NAME[name].kind for name in BUILD_ORDER]
    assert kinds == sorted(kinds)  # 'dimension' < 'fact'


@pytest.mark.parametrize("name", BUILD_ORDER)
def test_sql_renders_without_leftover_placeholders(name):
    sql = render_sql(FILES[name].read_text(encoding="utf-8"), "finance_lake")
    assert not re.search(r"\{[a-z_]+\}", sql)
    assert "finance_lake.silver." in sql or "finance_lake.gold." in sql or name in {"dim_date", "dim_hour"}


@pytest.mark.parametrize("name", BUILD_ORDER)
def test_models_are_single_select_statements(name):
    body = "\n".join(
        line for line in FILES[name].read_text(encoding="utf-8").splitlines() if not line.strip().startswith("--")
    ).strip()
    assert body.upper().startswith(("SELECT", "WITH"))
    assert ";" not in body
    assert not re.search(r"\b(INSERT|UPDATE|DELETE|DROP|CREATE|MERGE|TRUNCATE)\b", body, re.IGNORECASE)


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.name)
def test_foreign_keys_point_to_models_built_earlier(model):
    for fk in model.foreign_keys:
        assert fk.ref_table in MODELS_BY_NAME, fk
        assert BUILD_ORDER.index(fk.ref_table) < BUILD_ORDER.index(model.name), fk


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.name)
def test_primary_key_columns_are_selected_by_the_model(model):
    sql = FILES[model.name].read_text(encoding="utf-8")
    for col in model.primary_key:
        assert re.search(rf"\b{col}\b", sql), f"{model.name}.{col}"


def test_every_fact_is_linked_to_the_calendar_or_a_parent():
    for model in MODELS:
        if model.kind == "fact":
            refs = {fk.ref_table for fk in model.foreign_keys}
            assert "dim_date" in refs, model.name


def test_render_rejects_unknown_placeholders():
    with pytest.raises(KeyError, match="nope"):
        render_sql("SELECT {nope}", "finance_lake")


def test_render_params_expose_rule_thresholds():
    params = render_params("cat")
    assert params["catalog"] == "cat"
    assert params["alert_min_rules"] == str(ALERT_MIN_RULES)
    assert params["night_hours"] == "22, 23, 0, 1, 2, 3"


def test_rendered_fact_uses_rule_parameters():
    sql = render_sql(FILES["fact_card_transaction"].read_text(encoding="utf-8"), "finance_lake")
    assert "transaction_hour IN (22, 23, 0, 1, 2, 3)" in sql
    assert "RANGE BETWEEN 86400 PRECEDING AND CURRENT ROW" in sql


def test_build_tests_cover_keys_relationships_and_assertions():
    names = {t.name for t in build_tests(MODELS_BY_NAME["fact_card_transaction"], "finance_lake")}
    assert {"primary_key_unique", "not_null:transaction_id", "relationship:card_id->dim_cardholder",
            "relationship:transaction_hour->dim_hour", "assert:row_count_matches_silver",
            "assert:alert_matches_rule_count"} <= names
    for model in MODELS:
        for test in build_tests(model, "finance_lake"):
            assert "{" not in test.sql
