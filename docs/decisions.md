# Architecture Decision Records

Short records of the main engineering decisions, their context and trade-offs.

---

## ADR-001 · One finance lakehouse, organized by domain

**Status:** Accepted

**Context**
The project starts with **card fraud** and will grow to other finance domains (credit risk, markets,
corporate finance), each from a different public dataset. Creating one catalog per domain would duplicate
setup, grants and CI/CD; mixing every domain in flat schemas would make ownership unclear.

**Decision**
- One Unity Catalog catalog, `finance_lake`, with the usual medallion schemas (`landing`, `bronze`, `silver`, `gold`).
- The **domain** is part of every path and name:
  - landing: `/Volumes/finance_lake/landing/raw_files/<domain>/<TABLE_CODE>/`
  - Bronze: `finance_lake.bronze.<domain>_<code>` (e.g. `card_fraud_cctx`)
  - Silver / Gold: business names (`card_transaction`, `fact_card_transaction`), one model per business concept.
- A new domain = a new `SourceTable` in `config.py`, a Silver spec and Gold SQL models. The notebooks,
  quality gates, job and CI/CD are reused unchanged.

**Consequences**
- ✅ One setup, one job, one CI/CD pipeline and one set of grants for the whole portfolio.
- ✅ Shared dimensions (e.g. `dim_date`) are built once and reused by every domain.
- ⚠️ If domains ever need different owners or access rules, they can be split into schemas per domain
  without changing the code (names come from `config.py`).

---

## ADR-002 · Load the Kaggle train and test files together, keep the split as a column

**Status:** Accepted

**Context**
The dataset is published as `fraudTrain.csv` (2019 to mid-2020) and `fraudTest.csv` (second half of 2020).
The split exists for machine learning; for BI it is an artificial cut in the middle of the timeline.

**Decision**
- Both files land in the same folder and feed the same Bronze table.
- Silver derives `dataset_split` (`train` / `test`) from the source file name.
- BI uses the full two-year history; the planned ML module filters on `dataset_split`, so the original split
  stays reproducible.

**Consequences**
- ✅ Continuous time series for dashboards, no double maintenance.
- ✅ The Bronze reconciliation gate checks that **both** files were uploaded and that the row count matches the
  published total (1,296,675 + 555,719).

---

## ADR-003 · Use `trans_date_trans_time` as the event time, drop `unix_time`

**Status:** Accepted (confirmed by profiling all 1,852,394 rows)

**Context**
The source has two time columns. `trans_date_trans_time` covers 2019–2020, while `unix_time` ranges from
1,325,376,018 to 1,388,534,374 seconds, i.e. **2012–2013**. Profiling shows the gap is always exactly 2,556 or
2,557 days: `unix_time` is the same instant shifted by ~7 years (the leap day explains the two values).

**Decision**
- `transaction_at` is parsed from `trans_date_trans_time` (`yyyy-MM-dd HH:mm:ss`).
- `unix_time` is dropped in Silver (documented in the spec, so the schema guard still accounts for it).
- Time-based features in Gold (velocity, seconds since previous transaction) are computed from `transaction_at`.

**Consequences**
- ✅ One consistent clock for every KPI and feature.
- ✅ No information is lost: `unix_time` is fully redundant with `trans_date_trans_time`.

---

## ADR-004 · Metadata-driven Silver with quarantine, conservation checks and PII minimization

**Status:** Accepted

**Context**
The file mixes transaction data with personal data of the cardholder: full card number, name, street address,
ZIP, home coordinates and date of birth. Fraud analytics needs *some* of it (age, location, distance to the
merchant) but never the identifiers themselves.

**Decision**
- Reuse the **spec-driven Silver framework** from the previous project
  ([healthcare-lakehouse-databricks](https://github.com/juliocbarros/healthcare-lakehouse-databricks)):
  one `TableSpec` declares names, types, formats, keys, masking and derived columns; the framework
  generates the Spark SQL, quarantines rows that fail the rules and asserts
  `bronze = silver + quarantine + duplicates`.
- **PII minimization** in Silver:

  | Source | Silver | Why it is still useful |
  |---|---|---|
  | `cc_num` | `card_id` = SHA-256 hash | Stable key to follow a card over time |
  | `first`, `last` | initials | Readable labels without identifying anyone |
  | `street` | dropped | No analytical use |
  | `zip` | `zip3` (first 3 digits) | Regional analysis |
  | `lat`, `long` | rounded to 2 decimals (~1.1 km) | Distance to the merchant stays meaningful |
  | `dob` | `birth_year` | Age at transaction |

- `distance_km` (haversine between home and merchant) and `cardholder_age` are derived in Silver, so Gold never
  needs the raw values.
- Amounts must be strictly positive; anything else goes to `silver.dq_quarantine` with the reason.

**Alternatives considered**
- *Keyed hashing (HMAC) with a secret from a secret scope*: the right choice in production, because a plain
  hash of a 16-digit card number can be brute-forced. Not needed here: the data is synthetic and the hash only
  demonstrates the pattern.

**Consequences**
- ✅ No direct identifier exists outside Bronze; analysts and dashboards only read Silver / Gold.
- ✅ The masking rules are unit tested (`tests/test_silver_specs.py`) and end-to-end tested in Spark.
- ⚠️ Bronze still holds the raw file: access to the `bronze` schema must be restricted to the pipeline identity.

---

## ADR-005 · A transparent rule-based fraud baseline in Gold, features computed from the past only

**Status:** Accepted

**Context**
A fraud team needs two things from the data platform: **reporting** (how much fraud, where, when) and a
**detection baseline** to measure any future model against. A black-box model as the first step would hide
whether the data itself is sound.

**Decision**
- `fact_card_transaction` carries **behavioral features** per card: sequence number, seconds since the previous
  transaction, average amount of previous transactions, amount ratio and 24h velocity (count and amount).
  Window frames only include **past and current** rows, so every feature would be available at authorization
  time (no target leakage, ready for the ML module).
- Four explainable rules become boolean columns: high amount, night window, high velocity and amount spike.
  `is_alert` = at least 2 rules. Thresholds are parameters in
  [`gold_models.py`](../src/common/gold_models.py), rendered into the SQL and documented automatically.
- `fact_fraud_daily` stores the confusion-matrix counts (true / false positives, false negatives) per day and
  category, so BI can show alert precision, fraud capture rate and dollars caught.

**Consequences**
- ✅ Every alert can be explained in one sentence, which is what fraud analysts and auditors expect.
- ✅ Changing a threshold is a one-line, reviewed change (PR → CI → CD) and the impact is visible in the dashboard.
- ⚠️ Rules are a baseline, not the end state: the ML module will be compared against them on the `test` split.

---

## ADR-006 · CI/CD with GitHub Actions, bundles and a dedicated service principal

**Status:** Accepted (same pattern as the healthcare project)

**Decision**
- **CI** (every PR): `ruff`, unit tests, the **end-to-end Spark test** (Kaggle-format sample → Silver → Gold →
  all Gold data tests), docs freshness check and `databricks bundle validate`.
- **CD** (merge to `main`): `databricks bundle deploy -t prod`; running the pipeline is a manual
  `workflow_dispatch` option, to protect the Free Edition daily compute quota.
- A **dedicated service principal** for this project with OAuth M2M credentials stored as GitHub secrets
  and Unity Catalog privileges limited to the `finance_lake` catalog.

**Consequences**
- ✅ Production runs are reproducible and auditable; the deploy identity cannot touch other projects.
- ⚠️ Tables are owned by the service principal: analysts get read access through
  [`02_grant_read_access.sql`](../src/00_setup/02_grant_read_access.sql).

---

## ADR-007 · Expected rescued columns are declared, everything else is still schema drift

**Status:** Accepted (found on the first Databricks run)

**Context**
The first CSV column of the card fraud files has an **empty header**: it is the pandas index exported by the
dataset author. Auto Loader leaves a column without a name out of the inferred schema, so its value is stored in
`_rescued_data` on **every** row (`{"": "0", "_file_path": "..."}`). The Bronze gate treated any non-empty
`_rescued_data` as schema drift and failed with 1,852,394 rescued rows, even though no business column was affected.

**Decision**
- Known rescued columns are declared per table in `config.py` (`EXPECTED_RESCUED_KEYS`), with the reason.
- The gate parses `_rescued_data` as a map, removes the declared keys and Auto Loader's `_file_path`, and fails
  only if **anything else** is left. The notebook still prints how many rows carry rescued data.
- The index column is not renamed or forced into the schema: Bronze keeps the file as received.

**Consequences**
- ✅ The pipeline runs, and a real change in the source (a new or renamed column) still stops it.
- ✅ The exception is explicit, reviewed in a PR and covered by unit and Spark tests.
- ⚠️ A new table with the same pattern needs its own entry in `EXPECTED_RESCUED_KEYS`.
