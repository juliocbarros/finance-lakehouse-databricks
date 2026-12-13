import pytest

from common.config import SOURCE_TABLES
from common.silver_specs import SPECS, SPECS_BY_CODE

# Raw identifiers that must never reach Silver in clear text
FORBIDDEN_TARGETS = {
    "card_number", "cc_num", "first_name", "last_name", "street", "address", "birth_date", "dob", "zip",
}
PII_SOURCES = {"cc_num", "first", "last", "zip", "lat", "long", "dob"}

# Every column of the Kaggle file (the unnamed pandas index arrives as _c0)
CCTX_SOURCE_COLUMNS = {
    "_c0", "trans_date_trans_time", "cc_num", "merchant", "category", "amt", "first", "last", "gender", "street",
    "city", "state", "zip", "lat", "long", "city_pop", "job", "dob", "trans_num", "unix_time", "merch_lat",
    "merch_long", "is_fraud",
}


def test_one_spec_per_source_table():
    assert sorted(SPECS_BY_CODE) == sorted(SOURCE_TABLES)
    assert len(SPECS) == len(SPECS_BY_CODE)


@pytest.mark.parametrize("spec", SPECS, ids=lambda s: s.code)
def test_spec_is_valid(spec):
    spec.validate()


@pytest.mark.parametrize("spec", SPECS, ids=lambda s: s.code)
def test_entity_matches_project_config(spec):
    assert spec.entity == SOURCE_TABLES[spec.code].entity


def test_every_source_column_is_mapped_or_dropped():
    spec = SPECS_BY_CODE["CCTX"]
    assert spec.mapped_sources | set(spec.dropped) == CCTX_SOURCE_COLUMNS


def test_no_raw_identifier_column_names_in_silver():
    for spec in SPECS:
        assert not FORBIDDEN_TARGETS & set(spec.targets), spec.code


def test_personal_identifiers_are_masked():
    for col in SPECS_BY_CODE["CCTX"].columns:
        if col.source in PII_SOURCES:
            assert col.pii and col.transform, f"CCTX.{col.source} is mapped without masking"


def test_street_and_inconsistent_unix_time_are_dropped():
    assert {"street", "unix_time", "_c0"} <= set(SPECS_BY_CODE["CCTX"].dropped)


def test_fraud_features_are_derived_in_silver():
    derived = {name for name, _ in SPECS_BY_CODE["CCTX"].derived}
    assert {"transaction_date", "transaction_hour", "cardholder_age", "distance_km", "dataset_split"} <= derived
