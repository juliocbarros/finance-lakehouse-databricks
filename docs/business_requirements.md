# Business requirements — Card fraud

The Gold layer was designed **from business questions, not from the source file**. This document lists what a
card issuer's fraud and risk leadership needs to know, how each answer is measured and which Gold table delivers it.

- **Stakeholders:** Head of Fraud Operations, Chief Risk Officer, fraud analysts, finance (losses / chargebacks).
- **Period:** 2019-01-01 → 2020-12-31 (full history: train + test files, ADR-002).
- **Baseline values** will be filled in after the first full run on Databricks and are re-checked by the data
  tests on every run.

> ⚠️ The dataset is **synthetic** (Sparkov simulator). The goal is the data platform, the features and the
> measurement framework; values are not real fraud findings.

---

## 1. Executive scorecard

| # | Question | KPI definition | Gold source | Baseline |
|---|---|---|---|---|
| E1 | How much fraud do we have? | Fraud transactions ÷ transactions (fraud rate, by count) | `fact_fraud_daily` | _after first run_ |
| E2 | How much money do we lose? | Sum of fraudulent amounts; fraud amount ÷ total amount (basis points) | `fact_fraud_daily.fraud_amount` | _after first run_ |
| E3 | How many customers are affected? | Distinct cards with at least one fraud | `dim_cardholder.ever_defrauded` | _after first run_ |
| E4 | Is it getting better or worse? | Monthly fraud rate and losses, month over month | `fact_fraud_daily` × `dim_date` | _after first run_ |
| E5 | Does our detection work? | Fraud capture rate = true positives ÷ fraud transactions | `fact_fraud_daily` | _after first run_ |
| E6 | How much noise do analysts handle? | Alert precision = true positives ÷ alerts; alerts per 1,000 transactions | `fact_fraud_daily` | _after first run_ |
| E7 | How much money do the rules protect? | Fraud amount caught ÷ fraud amount | `fact_fraud_daily.fraud_amount_caught` | _after first run_ |

## 2. Where and when fraud happens

| # | Question | KPI / analysis | Gold source |
|---|---|---|---|
| W1 | Which merchant categories concentrate fraud? | Fraud rate and losses by category and channel (online vs in-person) | `fact_fraud_daily` × `dim_category` |
| W2 | At what time of day? | Fraud rate by hour and day part | `fact_card_transaction` × `dim_hour` |
| W3 | Which regions? | Fraud rate by state, city size | `fact_card_transaction` × `dim_cardholder` |
| W4 | Which merchants? | Top merchants by fraud count and amount (minimum volume filter) | `fact_card_transaction` × `dim_merchant` |
| W5 | Does fraud happen far from home? | Fraud rate by distance band (home ↔ merchant) | `fact_card_transaction.distance_km` |

## 3. Who is targeted

| # | Question | KPI / analysis | Gold source |
|---|---|---|---|
| P1 | Which age groups are most exposed? | Fraud rate by age band and gender | `fact_card_transaction` × `dim_cardholder` |
| P2 | How does a compromised card behave? | Velocity (transactions and amount in 24h) and amount ratio, fraud vs legitimate | `fact_card_transaction` |

## 4. Detection rules (baseline for the ML module)

| # | Question | KPI / analysis | Gold source |
|---|---|---|---|
| R1 | Which rule catches most fraud? | Capture rate and precision per rule flag | `fact_card_transaction.rule_*` |
| R2 | What is the trade-off between alerts and losses? | Alerts, precision and capture rate per threshold (`alert_min_rules`) | `fact_card_transaction.rules_triggered` |
| R3 | Do the rules hold on unseen data? | Same KPIs on `dataset_split = 'test'` only | `fact_card_transaction.dataset_split` |

---

## KPI definitions (for the Power BI measures)

| KPI | Formula |
|---|---|
| Fraud rate | `fraud_transactions ÷ transactions` |
| Fraud loss rate (bps) | `fraud_amount ÷ amount × 10,000` |
| Alert rate | `alerts ÷ transactions` |
| Precision | `true_positives ÷ alerts` |
| Capture rate (recall) | `true_positives ÷ (true_positives + false_negatives)` |
| False positive ratio | `false_positives ÷ true_positives` (legitimate customers bothered per fraud caught) |
| Dollar capture rate | `fraud_amount_caught ÷ fraud_amount` |
