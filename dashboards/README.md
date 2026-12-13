# Dashboards

> 🚧 **Next step.** The Gold layer is ready; the Power BI report is built in the next phase.

## Power BI report (planned)

- **Connection:** Azure Databricks connector → SQL warehouse of the workspace, **Import** mode,
  tables from `finance_lake.gold` only.
- **Model:** star schema as in [`docs/gold_data_model.md`](../docs/gold_data_model.md), versioned as a
  **PBIP** project (TMDL + PBIR) so every change is reviewable in Git.
- **Measures:** the KPI formulas in [`docs/business_requirements.md`](../docs/business_requirements.md#kpi-definitions-for-the-power-bi-measures)
  (fraud rate, loss rate in bps, alert precision, capture rate, dollar capture rate, false-positive ratio).

| Page | Purpose | Main visuals |
|---|---|---|
| **Fraud Overview** | How much fraud, where and when | KPI cards (E1–E4), monthly trend, category × channel, hour heatmap, state map |
| **Detection Performance** | How well the rules work, and at what cost | Capture rate vs precision, per-rule comparison, alerts funnel, train vs test |
