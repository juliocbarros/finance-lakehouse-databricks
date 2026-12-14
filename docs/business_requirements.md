# Business requirements — Card fraud

The Gold layer was designed **from business questions, not from the source file**. This document lists what a
card issuer's fraud and risk leadership needs to know, how each answer is measured and which Gold table delivers it.

- **Stakeholders:** Head of Fraud Operations, Chief Risk Officer, fraud analysts, finance (losses / chargebacks).
- **Period:** 2019-01-01 → 2020-12-31 (full history: train + test files, ADR-002).
- **Baseline values** come from the first full run on Databricks (2026-12-14) and were cross-checked by running the
  same code locally on the full files: every number below matched.

> ⚠️ The dataset is **synthetic** (Sparkov simulator). The goal is the data platform, the features and the
> measurement framework; values are not real fraud findings.

---

## 1. Executive scorecard

| # | Question | KPI definition | Gold source | Baseline |
|---|---|---|---|---|
| E1 | How much fraud do we have? | Fraud transactions ÷ transactions (fraud rate, by count) | `fact_fraud_daily` | **0.52%** (9,651 of 1,852,394) |
| E2 | How much money do we lose? | Sum of fraudulent amounts; fraud amount ÷ total amount (basis points) | `fact_fraud_daily.fraud_amount` | **$5.12M** = 394.6 bps of $129.8M |
| E3 | How many customers are affected? | Distinct cards with at least one fraud | `dim_cardholder.ever_defrauded` | **976 of 999** cards (97.7%) |
| E4 | Is it getting better or worse? | Monthly fraud rate and losses, month over month | `fact_fraud_daily` × `dim_date` | Monthly rate from 0.18% (Dec 2020) to 1.04% (Feb 2019), highest in Jan–Feb 2019 |
| E5 | Does our detection work? | Fraud capture rate = true positives ÷ fraud transactions | `fact_fraud_daily` | **57.8%** (5,573 frauds alerted) |
| E6 | How much noise do analysts handle? | Alert precision = true positives ÷ alerts; alerts per 1,000 transactions | `fact_fraud_daily` | **8.7%** precision; 34.8 alerts per 1,000 |
| E7 | How much money do the rules protect? | Fraud amount caught ÷ fraud amount | `fact_fraud_daily.fraud_amount_caught` | **86.7%** of fraud dollars |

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

## Baseline findings (first run)

**Rule performance** (`fact_card_transaction`, both splits):

| Rule | Transactions flagged | Frauds flagged | Precision | Capture rate |
|---|---:|---:|---:|---:|
| High amount (≥ $500) | 21,709 | 4,684 | 21.6% | 48.5% |
| Night window (22h–03h) | 435,021 | 8,169 | 1.9% | 84.6% |
| High velocity (≥ 10 in 24h) | 175,452 | 509 | 0.3% | 5.3% |
| Amount spike (≥ 5× card average) | 33,778 | 4,975 | 14.7% | 51.5% |
| **Alert = 2+ rules** | **64,392** | **5,573** | **8.7%** | **57.8%** |

**Threshold trade-off** (R2):

| Alert when at least… | Alerts | Precision | Capture rate |
|---|---:|---:|---:|
| 1 rule | 592,308 | 1.5% | 93.8% |
| **2 rules (current)** | **64,392** | **8.7%** | **57.8%** |
| 3 rules | 8,755 | 40.6% | 36.8% |

**Unseen data** (R3): on the `test` split the rules keep their capture rate (59.0% vs 57.4% on `train`), but
precision drops from 10.4% to 5.5%: the 2nd half of 2020 has a lower fraud rate, so the same rules raise
relatively more false alarms.

**Takeaways**
- Fraud is **small-ticket in count, large in money**: 0.52% of transactions but 3.9% of the dollars, so the rules
  catch 58% of fraud cases yet **87% of fraud dollars** (they favor high-value fraud).
- **When**: almost all fraud happens between 22h and 03h; the night rule alone captures 85% of it.
- **Where**: online categories have the highest rates (`shopping_net` 1.59%, `misc_net` 1.30%) and
  `shopping_net` alone accounts for $2.21M of the $5.12M lost.
- **Velocity is weak** in this dataset (5% capture): fraud here is not bursty, so the rule could be retuned or
  dropped. A model (ML module) should beat the 8.7% precision at the same capture rate.
- **Cost of noise**: 10.6 legitimate transactions are flagged for each fraud caught.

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
