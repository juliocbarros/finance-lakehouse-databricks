import pytest

from common.config import (
    EXCLUDED_FILES,
    EXPECTED_ROWS,
    SOURCE_FILES,
    SOURCE_TABLES,
    bronze_table_name,
    checkpoint_path,
    landing_path,
    parse_table_selection,
)

DOMAINS = {"card_fraud", "credit_risk", "markets", "corporate_finance"}


def test_source_tables_have_known_domains_and_kaggle_sources():
    for t in SOURCE_TABLES.values():
        assert t.domain in DOMAINS
        assert t.source_url.startswith("https://www.kaggle.com/datasets/")
        assert len(t.code) == 4 and t.code.isupper()


def test_entity_names_are_unique_snake_case():
    entities = [t.entity for t in SOURCE_TABLES.values()]
    assert len(entities) == len(set(entities))
    assert all(e == e.lower() and " " not in e for e in entities)


def test_every_table_declares_its_files_and_row_count():
    assert set(SOURCE_FILES) == set(SOURCE_TABLES)
    assert set(EXPECTED_ROWS) == set(SOURCE_TABLES)
    assert set(EXCLUDED_FILES) <= set(SOURCE_TABLES)
    assert SOURCE_FILES["CCTX"] == {"fraudTrain.csv", "fraudTest.csv"}
    assert EXPECTED_ROWS["CCTX"] == 1_852_394


@pytest.mark.parametrize("value", ["ALL", "all", "", "  "])
def test_selection_all_returns_every_table(value):
    assert parse_table_selection(value) == sorted(SOURCE_TABLES)


def test_selection_is_normalized_and_deduplicated():
    assert parse_table_selection(" cctx, CCTX") == ["CCTX"]


def test_selection_rejects_unknown_codes():
    with pytest.raises(ValueError, match="XXXX"):
        parse_table_selection("CCTX,XXXX")


def test_naming_conventions_are_domain_scoped():
    assert bronze_table_name("CCTX") == "finance_lake.bronze.card_fraud_cctx"
    assert landing_path("cctx") == "/Volumes/finance_lake/landing/raw_files/card_fraud/CCTX"
    assert checkpoint_path("CCTX", "workspace") == "/Volumes/workspace/bronze/checkpoints/card_fraud_cctx"
