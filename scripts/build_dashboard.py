"""Builds dashboards/card_fraud_overview.lvdash.json, the AI/BI dashboard deployed by the bundle.

Run from the repository root: python scripts/build_dashboard.py
Every dataset query and measure was validated against the full Gold tables (see docs/business_requirements.md).
"""

import json
import sys

OUT = sys.argv[1] if len(sys.argv) > 1 else "dashboards/card_fraud_overview.lvdash.json"


def lines(sql: str) -> list[str]:
    return [ln + "\n" for ln in sql.strip().splitlines()]


# ------------------------------------------------------------------------------------------------ datasets
DATASETS = {
    "ds_daily": ("Daily fraud by category", """
SELECT d.date, d.year_month, c.category_label, c.channel,
       f.transactions, f.amount, f.fraud_transactions, f.fraud_amount,
       f.alerts, f.true_positives, f.false_positives, f.false_negatives, f.fraud_amount_caught
FROM fact_fraud_daily f
JOIN dim_date d ON f.date_key = d.date_key
JOIN dim_category c ON f.category = c.category
"""),
    "ds_hour": ("Fraud by hour of day", """
SELECT to_date(f.transaction_at) AS date, c.channel, h.hour, h.hour_label, h.day_part,
       count(*) AS transactions, sum(CASE WHEN f.is_fraud THEN 1 ELSE 0 END) AS fraud_transactions
FROM fact_card_transaction f
JOIN dim_hour h ON f.transaction_hour = h.hour
JOIN dim_category c ON f.category = c.category
GROUP BY ALL
"""),
    "ds_cardholder": ("Fraud by cardholder profile", """
SELECT to_date(f.transaction_at) AS date, c.channel, ch.age_band_2020 AS age_band,
       CASE ch.gender WHEN 'F' THEN 'Female' WHEN 'M' THEN 'Male' END AS gender,
       count(*) AS transactions, sum(CASE WHEN f.is_fraud THEN 1 ELSE 0 END) AS fraud_transactions
FROM fact_card_transaction f
JOIN dim_cardholder ch ON f.card_id = ch.card_id
JOIN dim_category c ON f.category = c.category
GROUP BY ALL
"""),
    "ds_rules": ("Rule performance", """
WITH base AS (
  SELECT to_date(f.transaction_at) AS date, c.channel, f.dataset_split, f.is_fraud,
         f.rule_high_amount, f.rule_night_window, f.rule_high_velocity, f.rule_amount_spike, f.is_alert
  FROM fact_card_transaction f
  JOIN dim_category c ON f.category = c.category
)
SELECT date, channel, dataset_split, rule,
       sum(CASE WHEN flagged THEN 1 ELSE 0 END) AS flagged,
       sum(CASE WHEN flagged AND is_fraud THEN 1 ELSE 0 END) AS frauds_flagged,
       sum(CASE WHEN is_fraud THEN 1 ELSE 0 END) AS fraud_transactions
FROM base
LATERAL VIEW stack(5,
  '1 High amount', rule_high_amount,
  '2 Night window', rule_night_window,
  '3 High velocity', rule_high_velocity,
  '4 Amount spike', rule_amount_spike,
  '5 Alert (2+ rules)', is_alert) r AS rule, flagged
GROUP BY ALL
"""),
    "ds_threshold": ("Alert threshold trade-off", """
SELECT to_date(f.transaction_at) AS date, c.channel,
       concat(CAST(k.min_rules AS STRING), '+ rules') AS alert_threshold,
       sum(CASE WHEN f.rules_triggered >= k.min_rules THEN 1 ELSE 0 END) AS alerts,
       sum(CASE WHEN f.rules_triggered >= k.min_rules AND f.is_fraud THEN 1 ELSE 0 END) AS true_positives,
       sum(CASE WHEN f.is_fraud THEN 1 ELSE 0 END) AS fraud_transactions
FROM fact_card_transaction f
JOIN dim_category c ON f.category = c.category
CROSS JOIN (SELECT explode(array(1, 2, 3, 4)) AS min_rules) k
GROUP BY ALL
"""),
}

MEASURES = {
    "ds_daily": [
        ("Transactions", "SUM(`transactions`)"),
        ("Fraud Transactions", "SUM(`fraud_transactions`)"),
        ("Fraud Rate", "SUM(`fraud_transactions`) * 1.0 / SUM(`transactions`)"),
        ("Fraud Losses", "SUM(`fraud_amount`)"),
        ("Loss Rate bps", "SUM(`fraud_amount`) * 10000.0 / SUM(`amount`)"),
        ("Alerts", "SUM(`alerts`)"),
        ("True Positives", "SUM(`true_positives`)"),
        ("False Positives", "SUM(`false_positives`)"),
        ("Alert Precision", "SUM(`true_positives`) * 1.0 / SUM(`alerts`)"),
        ("Capture Rate", "SUM(`true_positives`) * 1.0 / SUM(`fraud_transactions`)"),
        ("Dollar Capture Rate", "SUM(`fraud_amount_caught`) * 1.0 / SUM(`fraud_amount`)"),
    ],
    "ds_hour": [("Fraud Rate", "SUM(`fraud_transactions`) * 1.0 / SUM(`transactions`)")],
    "ds_cardholder": [("Fraud Rate", "SUM(`fraud_transactions`) * 1.0 / SUM(`transactions`)")],
    "ds_rules": [
        ("Precision", "SUM(`frauds_flagged`) * 1.0 / SUM(`flagged`)"),
        ("Capture Rate", "SUM(`frauds_flagged`) * 1.0 / SUM(`fraud_transactions`)"),
    ],
    "ds_threshold": [
        ("Precision", "SUM(`true_positives`) * 1.0 / SUM(`alerts`)"),
        ("Capture Rate", "SUM(`true_positives`) * 1.0 / SUM(`fraud_transactions`)"),
    ],
}

PCT = {"type": "number-percent", "decimalPlaces": {"type": "max", "places": 1}}
PCT2 = {"type": "number-percent", "decimalPlaces": {"type": "max", "places": 2}}
USD = {"type": "number-currency", "currencyCode": "USD", "abbreviation": "compact",
       "decimalPlaces": {"type": "max", "places": 2}}
COUNT = {"type": "number", "abbreviation": "compact", "decimalPlaces": {"type": "max", "places": 2}}

CORAL, TEAL, NAVY, AMBER = "#E15759", "#59A14F", "#4E79A7", "#F28E2C"
CHANNEL_COLORS = [{"value": "Online", "color": CORAL}, {"value": "In-person", "color": NAVY},
                  {"value": "Unspecified", "color": "#BAB0AC"}]


def m(name):
    return {"name": f"measure({name})", "expression": f"MEASURE(`{name}`)"}


def f(col):
    return {"name": col, "expression": f"`{col}`"}


def query(ds, fields, disaggregated=False, orders=None):
    q = {"datasetName": ds, "fields": fields, "disaggregated": disaggregated}
    if orders:
        q["orders"] = orders
    return [{"name": "main_query", "query": q}]


def place(widget, x, y, w, h):
    return {"widget": widget, "position": {"x": x, "y": y, "width": w, "height": h}}


def text(name, md, x, y, w, h):
    return place({"name": name, "multilineTextboxSpec": {"lines": lines(md)}}, x, y, w, h)


def counter(name, ds, measure, title, fmt, x, y, desc=None):
    frame = {"title": title, "showTitle": True}
    if desc:
        frame.update(description=desc, showDescription=True)
    return place({
        "name": name,
        "queries": query(ds, [m(measure)]),
        "spec": {"version": 2, "widgetType": "counter", "frame": frame,
                 "encodings": {"value": {"fieldName": f"measure({measure})", "displayName": title, "format": fmt}}},
    }, x, y, 3, 3)


def chart(name, wtype, ds, fields, x_enc, y_enc, title, pos, color=None, mark=None, desc=None, orders=None):
    enc = {"x": x_enc, "y": y_enc}
    if color:
        enc["color"] = color
    frame = {"title": title, "showTitle": True}
    if desc:
        frame.update(description=desc, showDescription=True)
    spec = {"version": 3, "widgetType": wtype, "encodings": enc, "frame": frame}
    if mark:
        spec["mark"] = mark
    return place({"name": name, "queries": query(ds, fields, orders=orders), "spec": spec}, *pos)


def filter_widget(name, wtype, field, title, pos):
    widgets_queries, enc_fields = [], []
    for ds in DATASETS:
        qn = f"{name}_{ds}"
        widgets_queries.append({"name": qn, "query": {"datasetName": ds, "fields": [f(field)], "disaggregated": False}})
        enc_fields.append({"fieldName": field, "displayName": title, "queryName": qn})
    return place({"name": name, "queries": widgets_queries,
                  "spec": {"version": 2, "widgetType": wtype, "encodings": {"fields": enc_fields},
                           "frame": {"showTitle": True, "title": title}}}, *pos)


# ------------------------------------------------------------------------------------------------ page 1
overview = [
    text("title", """
# Card Fraud — Overview
**1.85M card transactions (2019–2020), 999 cardholders, 693 merchants.** Fraud is rare in count but expensive:
0.5% of transactions carry ~4% of the dollars, concentrated in **online** categories and at **night**.
Data: `finance_lake.gold` (synthetic Kaggle dataset). Use the **Filters** page to slice by date or channel.
""", 0, 0, 12, 2),
    counter("kpi_transactions", "ds_daily", "Transactions", "Transactions", COUNT, 0, 2),
    counter("kpi_fraud_rate", "ds_daily", "Fraud Rate", "Fraud rate", PCT2, 3, 2, "Fraud transactions ÷ transactions"),
    counter("kpi_losses", "ds_daily", "Fraud Losses", "Fraud losses", USD, 6, 2, "Sum of fraudulent amounts"),
    counter("kpi_loss_bps", "ds_daily", "Loss Rate bps", "Loss rate (bps)",
            {"type": "number-plain", "decimalPlaces": {"type": "max", "places": 1}}, 9, 2,
            "Fraud dollars per 10,000 dollars spent"),
    chart("trend_fraud_rate", "line", "ds_daily",
          [{"name": "monthly(date)", "expression": 'DATE_TRUNC("MONTH", `date`)'}, f("channel"), m("Fraud Rate")],
          {"fieldName": "monthly(date)", "scale": {"type": "temporal"}, "displayName": "Month"},
          {"fieldName": "measure(Fraud Rate)", "scale": {"type": "quantitative"}, "displayName": "Fraud rate",
           "format": PCT},
          "Monthly fraud rate by channel", (0, 5, 8, 6),
          color={"fieldName": "channel", "scale": {"type": "categorical", "mappings": CHANNEL_COLORS},
                 "displayName": "Channel"},
          desc="Online categories carry the highest fraud rate (1.2% vs 0.8% in-person)"),
    chart("losses_by_channel", "bar", "ds_daily", [f("channel"), m("Fraud Losses")],
          {"fieldName": "channel", "scale": {"type": "categorical"},
           "displayName": "Channel"},
          {"fieldName": "measure(Fraud Losses)", "scale": {"type": "quantitative"}, "displayName": "Fraud losses",
           "format": USD},
          "Fraud losses by channel", (8, 5, 4, 6),
          color={"fieldName": "channel", "scale": {"type": "categorical", "mappings": CHANNEL_COLORS},
                 "displayName": "Channel"}),
    chart("rate_by_hour", "bar", "ds_hour", [f("hour_label"), f("day_part"), m("Fraud Rate")],
          {"fieldName": "hour_label", "scale": {"type": "categorical", "sort": {"by": "alphabetical"}},
           "displayName": "Hour"},
          {"fieldName": "measure(Fraud Rate)", "scale": {"type": "quantitative"}, "displayName": "Fraud rate",
           "format": PCT},
          "Fraud rate by hour of day", (0, 11, 6, 6),
          color={"fieldName": "day_part", "scale": {"type": "categorical", "mappings": [
              {"value": "Night", "color": CORAL}, {"value": "Evening", "color": AMBER},
              {"value": "Morning", "color": NAVY}, {"value": "Afternoon", "color": "#76B7B2"}]},
              "displayName": "Day part"},
          desc="Fraud clusters between 22:00 and 03:00"),
    chart("losses_by_category", "bar", "ds_daily", [f("category_label"), m("Fraud Losses")],
          {"fieldName": "measure(Fraud Losses)", "scale": {"type": "quantitative"}, "displayName": "Fraud losses",
           "format": USD},
          {"fieldName": "category_label", "scale": {"type": "categorical"},
           "displayName": "Category"},
          "Fraud losses by merchant category", (6, 11, 6, 6)),
    chart("rate_by_age", "bar", "ds_cardholder", [f("age_band"), f("gender"), m("Fraud Rate")],
          {"fieldName": "age_band", "scale": {"type": "categorical", "sort": {"by": "alphabetical"}},
           "displayName": "Age band (in 2020)"},
          {"fieldName": "measure(Fraud Rate)", "scale": {"type": "quantitative"}, "displayName": "Fraud rate",
           "format": PCT2},
          "Fraud rate by cardholder age and gender", (0, 17, 12, 5),
          color={"fieldName": "gender", "scale": {"type": "categorical", "mappings": [
              {"value": "Female", "color": "#B07AA1"}, {"value": "Male", "color": NAVY}]}, "displayName": "Gender"},
          mark={"layout": "group"}),
]

# ------------------------------------------------------------------------------------------------ page 2
detection = [
    text("title_detection", """
# Detection Performance — rule-based baseline
Four explainable rules (high amount, night window, 24h velocity, amount spike); an **alert** is raised when
**2+ rules** fire. The rules catch **~58% of fraud cases but ~87% of fraud dollars**, at the cost of low precision:
~11 legitimate transactions are flagged per fraud caught. This is the baseline the ML module has to beat.
""", 0, 0, 12, 2),
    counter("kpi_alerts", "ds_daily", "Alerts", "Alerts", COUNT, 0, 2, "Transactions flagged by 2+ rules"),
    counter("kpi_precision", "ds_daily", "Alert Precision", "Alert precision", PCT, 3, 2,
            "Share of alerts that were fraud"),
    counter("kpi_capture", "ds_daily", "Capture Rate", "Fraud capture rate", PCT, 6, 2,
            "Share of fraud transactions alerted"),
    counter("kpi_dollar_capture", "ds_daily", "Dollar Capture Rate", "Fraud dollars caught", PCT, 9, 2,
            "Share of fraud dollars alerted"),
    chart("rules_comparison", "bar", "ds_rules", [f("rule"), m("Precision"), m("Capture Rate")],
          {"fieldName": "rule", "scale": {"type": "categorical", "sort": {"by": "alphabetical"}},
           "displayName": "Rule"},
          {"scale": {"type": "quantitative"}, "format": PCT, "fields": [
              {"fieldName": "measure(Precision)", "displayName": "Precision"},
              {"fieldName": "measure(Capture Rate)", "displayName": "Capture rate"}]},
          "Precision vs capture rate per rule", (0, 5, 6, 6), mark={"layout": "group"},
          desc="Night window catches most fraud but is noisy; velocity adds little on this dataset"),
    chart("threshold_tradeoff", "bar", "ds_threshold", [f("alert_threshold"), m("Precision"), m("Capture Rate")],
          {"fieldName": "alert_threshold", "scale": {"type": "categorical", "sort": {"by": "alphabetical"}},
           "displayName": "Alert when"},
          {"scale": {"type": "quantitative"}, "format": PCT, "fields": [
              {"fieldName": "measure(Precision)", "displayName": "Precision"},
              {"fieldName": "measure(Capture Rate)", "displayName": "Capture rate"}]},
          "Alert threshold trade-off", (6, 5, 6, 6), mark={"layout": "group"},
          desc="Requiring more rules raises precision and lowers capture (current setting: 2+ rules)"),
    chart("alerts_by_month", "bar", "ds_daily",
          [{"name": "monthly(date)", "expression": 'DATE_TRUNC("MONTH", `date`)'}, m("True Positives"),
           m("False Positives")],
          {"fieldName": "monthly(date)", "scale": {"type": "temporal"}, "displayName": "Month"},
          {"scale": {"type": "quantitative"}, "format": COUNT, "fields": [
              {"fieldName": "measure(True Positives)", "displayName": "Fraud alerted (true positives)"},
              {"fieldName": "measure(False Positives)", "displayName": "Legitimate alerted (false positives)"}]},
          "Monthly alerts by outcome", (0, 11, 8, 6),
          desc="Analyst workload: every bar is an alert to review"),
    chart("train_vs_test", "bar", "ds_rules",
          [f("dataset_split"), m("Precision"), m("Capture Rate")],
          {"fieldName": "dataset_split", "scale": {"type": "categorical", "sort": {
              "by": "custom-order", "orderedValues": ["train", "test"]}}, "displayName": "Period"},
          {"scale": {"type": "quantitative"}, "format": PCT, "fields": [
              {"fieldName": "measure(Precision)", "displayName": "Precision"},
              {"fieldName": "measure(Capture Rate)", "displayName": "Capture rate"}]},
          "Alert (2+ rules): train vs test period", (8, 11, 4, 6), mark={"layout": "group"},
          desc="Test = 2nd half of 2020 (unseen period)"),
]
# The train/test widget must only look at the alert rule, not at every rule
for item in detection:
    if item["widget"]["name"] == "train_vs_test":
        item["widget"]["queries"][0]["query"]["filters"] = [
            {"expression": "`rule` = '5 Alert (2+ rules)'"}]

filters_page = [
    filter_widget("filter_date", "filter-date-range-picker", "date", "Date", (0, 0, 6, 2)),
    filter_widget("filter_channel", "filter-multi-select", "channel", "Channel", (6, 0, 6, 2)),
]

dashboard = {
    "datasets": [
        {"name": name, "displayName": disp, "queryLines": lines(sql),
         "columns": [{"displayName": n, "expression": e} for n, e in MEASURES[name]]}
        for name, (disp, sql) in DATASETS.items()
    ],
    "pages": [
        {"name": "overview", "displayName": "Fraud Overview", "pageType": "PAGE_TYPE_CANVAS",
         "layoutVersion": "GRID_V1", "layout": overview},
        {"name": "detection", "displayName": "Detection Performance", "pageType": "PAGE_TYPE_CANVAS",
         "layoutVersion": "GRID_V1", "layout": detection},
        {"name": "filters", "displayName": "Filters", "pageType": "PAGE_TYPE_GLOBAL_FILTERS",
         "layoutVersion": "GRID_V1", "layout": filters_page},
    ],
    "uiSettings": {"theme": {
        "canvasBackgroundColor": {"light": "#F7F8FA", "dark": "#1F272D"},
        "widgetBackgroundColor": {"light": "#FFFFFF", "dark": "#11171C"},
        "widgetBorderColor": {"light": "#FFFFFF", "dark": "#11171C"},
        "fontColor": {"light": "#1D2B3A", "dark": "#E8ECF0"},
        "selectionColor": {"light": "#2272B4", "dark": "#8ACAFF"},
        "visualizationColors": [NAVY, CORAL, AMBER, "#76B7B2", TEAL, "#EDC948", "#B07AA1", "#9C755F"],
        "widgetHeaderAlignment": "LEFT",
        "widgetCornerRadius": 8,
    }},
}

with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(dashboard, fh, indent=2, ensure_ascii=False)
    fh.write("\n")
print(OUT)
