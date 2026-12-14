# Dashboards

## Databricks AI/BI dashboard — "Card Fraud — Overview & Detection"

Defined as code and deployed by the bundle (CD), so it is versioned, reviewed and reproducible:

| File | Role |
|---|---|
| [`card_fraud_overview.lvdash.json`](card_fraud_overview.lvdash.json) | Dashboard definition (generated) |
| [`../scripts/build_dashboard.py`](../scripts/build_dashboard.py) | Generator: datasets, measures, widgets, layout, theme |
| [`../resources/card_fraud_dashboard.dashboard.yml`](../resources/card_fraud_dashboard.dashboard.yml) | Bundle resource: warehouse, catalog `finance_lake`, schema `gold` |
| [`../tests/test_dashboard.py`](../tests/test_dashboard.py) | CI checks: JSON in sync with the generator, bare Gold table names, field bindings, filter coverage |

| Page | Content |
|---|---|
| **Fraud Overview** | KPIs (transactions, fraud rate, losses, loss rate in bps), monthly fraud rate by channel, losses by channel and category, fraud rate by hour and by age / gender |
| **Detection Performance** | KPIs (alerts, precision, capture rate, dollars caught), precision vs capture per rule, alert-threshold trade-off, monthly alerts by outcome, train vs test |
| **Filters** | Date range and channel, applied to every dataset |

To change it: edit `scripts/build_dashboard.py`, run `python scripts/build_dashboard.py`, open a PR.
Edits made in the Databricks UI are overwritten by the next deploy.

## Power BI report (next)

- **Connection:** Azure Databricks connector → SQL warehouse, **Import** mode, tables from `finance_lake.gold` only.
- **Model:** star schema as in [`docs/gold_data_model.md`](../docs/gold_data_model.md), versioned as a **PBIP** project.
- **Measures:** the KPI formulas in [`docs/business_requirements.md`](../docs/business_requirements.md#kpi-definitions-for-the-power-bi-measures).
