# Finance Lakehouse on Databricks

End-to-end data engineering project that turns raw **credit card transactions** into an analytics-ready
**star schema** with fraud features and a measurable, rule-based detection baseline, using the **Medallion
Architecture** on **Databricks** with **Unity Catalog**, **Delta Lake** and **PySpark**.

The lakehouse is organized by **domain**: card fraud is the first one; credit risk, markets and corporate
finance follow on the same platform (see the [roadmap](#roadmap)).

> 🚧 **Status:** pipeline running end to end on Databricks (1.85M rows in under 2 minutes, all quality gates and
> 31 data tests green). Next: the Power BI report.

---

## Results (first run)

| Fraud rate | Fraud losses | Rule alerts: capture | Rule alerts: precision | Fraud dollars caught |
|---:|---:|---:|---:|---:|
| 0.52% | $5.12M (395 bps) | 57.8% | 8.7% | 86.7% |

A transparent 4-rule baseline already protects 87% of fraud dollars; precision is the gap the ML module must close.
Details: [baseline findings](docs/business_requirements.md#baseline-findings-first-run).

## Business context

A card issuer processes ~1.85M card authorizations over two years (2019–2020) from ~1,000 cardholders at ~800
merchants. About 0.5% are fraudulent. The fraud team needs to know **how much fraud happens, where, when and to
whom**, and to **measure how well detection rules work** before investing in machine learning:

- Fraud rate and losses, and their trend
- Fraud concentration by merchant category, channel (online vs in-person), hour, region and age group
- Alert volume, precision and fraud capture rate of the detection rules

Full list of questions and KPI definitions: [`docs/business_requirements.md`](docs/business_requirements.md).

## Architecture

```mermaid
flowchart LR
    A[Kaggle CSVs<br/>train + test · 1.85M rows] -->|Upload| B[(Landing<br/>UC Volume)]
    B -->|Auto Loader| C[(Bronze<br/>raw Delta)]
    C -->|reconciliation gate| C
    C -->|spec-driven PySpark<br/>quarantine · PII minimization| D[(Silver<br/>clean · typed)]
    D -->|SQL models + data tests<br/>features · fraud rules| E[(Gold<br/>star schema)]
    E --> F[AI/BI dashboard<br/>deployed by the bundle]
    E --> G[Power BI report]
```

| Layer   | Unity Catalog object                 | Responsibility                                                   |
|---------|--------------------------------------|------------------------------------------------------------------|
| Landing | `finance_lake.landing.raw_files`     | Raw files exactly as received, one folder per domain             |
| Bronze  | `finance_lake.bronze`                | Raw Delta tables + ingestion metadata (file, timestamp)          |
| Silver  | `finance_lake.silver`                | Typing, deduplication, data quality quarantine, PII minimization |
| Gold    | `finance_lake.gold`                  | Facts and dimensions, behavioral features, fraud rule flags      |

## Gold model

```mermaid
erDiagram
    dim_cardholder ||--o{ fact_card_transaction : card_id
    dim_merchant ||--o{ fact_card_transaction : merchant_name
    dim_category ||--o{ fact_card_transaction : category
    dim_hour ||--o{ fact_card_transaction : transaction_hour
    dim_date ||--o{ fact_card_transaction : transaction_date_key
    dim_category ||--o{ fact_fraud_daily : category
    dim_date ||--o{ fact_fraud_daily : date_key
```

- **`fact_card_transaction`** — one row per transaction with **behavioral features computed from the card's past
  only** (sequence, time since previous, 24h velocity, amount vs history) and four explainable **rule flags**
  (high amount, night window, velocity, amount spike) → `is_alert`.
- **`fact_fraud_daily`** — daily summary per category with confusion-matrix counts, so BI can show alert
  precision, capture rate and dollars caught.

Details and every data test: [`docs/gold_data_model.md`](docs/gold_data_model.md) (generated from code).

## Tech stack

Databricks (Free Edition) · Unity Catalog · Delta Lake · PySpark · Spark SQL · Auto Loader ·
Declarative Automation Bundles · AI/BI dashboards · GitHub Actions · Power BI (PBIP)

## Repository structure

```
├── databricks.yml        # Bundle definition (jobs as code)
├── resources/            # Orchestration job: Bronze → reconciliation → Silver → Gold + data tests
├── src/
│   ├── common/           # Config, Silver specs & framework, Gold model registry (pure Python, unit tested)
│   ├── 00_setup/         # Catalog, schemas, volume, grants
│   ├── bronze/           # Auto Loader ingestion + reconciliation gate
│   ├── silver/           # Spec-driven cleansing, dedup, quarantine & PII minimization
│   └── gold/             # Star schema: one SQL model per table + build/test notebook
├── scripts/              # Data upload and docs generators
├── tests/                # Unit tests + end-to-end Spark test on a Kaggle-format sample
├── docs/                 # Requirements, data models, decisions (ADRs), upload guide
├── dashboards/           # AI/BI dashboard (JSON, deployed by the bundle) and Power BI project
└── .github/workflows/    # CI / CD
```

## Key engineering decisions

Full records in [`docs/decisions.md`](docs/decisions.md).

- **ADR-001** · One finance lakehouse organized by domain, ready for credit, markets and corporate finance
- **ADR-002** · Train and test files loaded together, split kept as a column for the future ML module
- **ADR-003** · A single, consistent event clock (the source's `unix_time` disagrees with the transaction timestamp)
- **ADR-004** · Metadata-driven Silver with quarantine, row conservation and PII minimization (hashed card number,
  initials, ZIP3, rounded coordinates, birth year)
- **ADR-005** · Transparent rule-based fraud baseline, with leakage-free features computed from the past only
- **ADR-006** · CI/CD with bundles and a least-privilege service principal
- **ADR-007** · Expected rescued columns declared explicitly; any other rescued column still fails the Bronze gate

## Quality and testing

- **Bronze reconciliation:** both source files landed and ingested, row count equals the published total,
  no schema drift. Any failure stops the job.
- **Silver conservation:** `bronze = silver + quarantine + duplicates`; invalid values go to
  `silver.dq_quarantine` with the failed rule.
- **Gold data tests** after every build: primary keys, not-nulls, relationships and business rules
  (no row lost or duplicated between layers, alerts consistent with rules, daily totals = transactions).
- **CI on every PR:** `ruff`, unit tests and an **end-to-end Spark test** that runs the real Silver and Gold code
  on a Kaggle-format sample and executes every Gold data test.

## How to run

1. Download the dataset and upload it to the landing volume — see [`docs/data_upload.md`](docs/data_upload.md).
2. Run [`src/00_setup/01_create_catalog_schemas_volume.sql`](src/00_setup/01_create_catalog_schemas_volume.sql)
   (before the upload).
3. Deploy and run the job: `databricks bundle deploy` then `databricks bundle run finance_pipeline`
   (or let CD deploy it to `prod`).
4. Grant read access with [`src/00_setup/02_grant_read_access.sql`](src/00_setup/02_grant_read_access.sql).

Locally: `pip install ruff pytest pyspark==3.5.3` (Java 17), then `ruff check . && pytest -q`.

## Roadmap

**Domain 1 — Card fraud**
- [x] Repository structure, Unity Catalog setup, upload script
- [x] Bronze ingestion with Auto Loader + reconciliation gate
- [x] Silver: spec-driven typing, quarantine and PII minimization ([data model](docs/silver_data_model.md))
- [x] Business requirements mapped to KPIs ([doc](docs/business_requirements.md))
- [x] Gold star schema with fraud features, rule flags and data tests ([data model](docs/gold_data_model.md))
- [x] Orchestration job (bundle) + CI/CD
- [x] First full run on Databricks and baseline KPIs ([results](docs/business_requirements.md#baseline-findings-first-run))
- [x] Databricks AI/BI dashboard as code, deployed by CD ([details](dashboards/README.md))
- [ ] Power BI report: Fraud Overview and Detection Performance (PBIP)
- [ ] ML model (MLflow) compared against the rule baseline on the test split

**Next domains**
- [ ] Credit risk (loan defaults)
- [ ] Markets (prices, returns, volatility, portfolio)
- [ ] Corporate finance (P&L, budget vs actual, cash flow)

## Dataset

[Credit Card Transactions Fraud Detection Dataset](https://www.kaggle.com/datasets/kartik2112/fraud-detection)
on Kaggle, generated with the Sparkov simulator. All data is **synthetic**; no real cardholder information is used.
PII minimization is implemented to demonstrate payment-data handling best practices.

## Author

**Julio Barros** — Data Engineer / BI Developer · [GitHub](https://github.com/juliocbarros)
