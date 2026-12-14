from common.quality import TableFacts, reconcile, unexpected_rescued_condition

FILES = {"fraudTrain.csv", "fraudTest.csv"}


def facts(**overrides) -> TableFacts:
    base = dict(
        code="CCTX",
        landing_files=set(FILES),
        bronze_files=set(FILES),
        bronze_rows=1_852_394,
        rescued_rows=0,
        expected_rows=1_852_394,
        source_files=set(FILES),
    )
    base.update(overrides)
    return TableFacts(**base)


def test_reconciled_table_has_no_issues():
    assert reconcile(facts()) == []


def test_source_file_not_uploaded_is_reported():
    issues = reconcile(facts(landing_files={"fraudTrain.csv"}, bronze_files={"fraudTrain.csv"}, expected_rows=None))
    assert len(issues) == 1 and "missing in the landing volume" in issues[0] and "fraudTest.csv" in issues[0]


def test_landed_file_not_ingested_is_reported():
    issues = reconcile(facts(bronze_files={"fraudTrain.csv"}, expected_rows=None))
    assert len(issues) == 1 and "not ingested" in issues[0]


def test_unexpected_file_in_bronze_is_reported():
    issues = reconcile(facts(bronze_files=FILES | {"old.csv"}, expected_rows=None))
    assert any("not expected" in i for i in issues)


def test_excluded_file_is_not_required():
    landed = FILES | {"sample.csv"}
    assert reconcile(facts(landing_files=landed, excluded_files={"sample.csv"})) == []


def test_row_count_mismatch_is_reported():
    issues = reconcile(facts(bronze_rows=100))
    assert any("!= expected" in i for i in issues)


def test_unknown_expected_count_skips_row_check():
    assert reconcile(facts(bronze_rows=123, expected_rows=None)) == []


def test_empty_table_and_schema_drift_are_reported():
    issues = reconcile(facts(bronze_rows=0, rescued_rows=5, expected_rows=None))
    assert any("empty" in i for i in issues)
    assert any("schema drift" in i for i in issues)


def test_unexpected_rescued_condition_ignores_known_keys_and_file_path():
    sql = unexpected_rescued_condition({"", "_c0"})
    assert sql.startswith("_rescued_data IS NOT NULL")
    assert "array('', '_c0', '_file_path')" in sql


def test_unexpected_rescued_condition_escapes_quotes():
    assert "'it''s'" in unexpected_rescued_condition({"it's"})
