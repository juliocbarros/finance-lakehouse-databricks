"""Tiny deterministic sample in the exact layout of the Kaggle files (fraudTrain.csv / fraudTest.csv).

Used by the Spark tests to run Bronze → Silver → Gold locally, without the real dataset.
"""

from __future__ import annotations

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

HEADER = [
    "", "trans_date_trans_time", "cc_num", "merchant", "category", "amt", "first", "last", "gender", "street",
    "city", "state", "zip", "lat", "long", "city_pop", "job", "dob", "trans_num", "unix_time", "merch_lat",
    "merch_long", "is_fraud",
]

CARDS = [
    # cc_num, first, last, gender, street, city, state, zip, lat, long, city_pop, job, dob
    ("2703186189652095", "Jennifer", "Banks", "F", "561 Perry Cove", "Moravian Falls", "NC", "28654",
     36.0788, -81.1781, 3495, "Psychologist, counselling", "1988-03-09"),
    ("630423337322", "Stephanie", "Gill", "F", "43039 Riley Greens", "Orient", "WA", "99160",
     48.8878, -118.2105, 149, "Special educational needs teacher", "1978-06-21"),
    ("38859492057661", "Edward", "Sanchez", "M", "594 White Dale Suite 530", "Malad City", "ID", "83252",
     42.1808, -112.262, 4154, "Nature conservation officer", "1962-01-19"),
    ("3534093764340240", "Jeremy", "White", "M", "9443 Cynthia Court Apt. 038", "Boulder", "MT", "59632",
     46.2306, -112.1138, 1939, "Patent attorney", "1967-01-12"),
    ("375534208663984", "Tyler", "Garcia", "M", "408 Bradley Rest", "Doe Hill", "VA", "24433",
     38.4207, -79.4629, 99, "Dance movement psychotherapist", "1986-03-28"),
    ("4767265376804500", "Jennifer", "Conner", "F", "32941 Krystal Mill Apt. 552", "Dublin", "PA", "18917",
     40.375, -75.2045, 2158, "Transport planner", "1961-06-19"),
]
CATEGORIES = [
    ("grocery_pos", 60), ("gas_transport", 45), ("food_dining", 30), ("shopping_net", 80), ("shopping_pos", 70),
    ("misc_net", 40), ("entertainment", 35), ("health_fitness", 25), ("home", 55), ("kids_pets", 40),
    ("personal_care", 20), ("travel", 120), ("misc_pos", 30), ("grocery_net", 50),
]
MERCHANTS = ["fraud_Rippin, Kub and Mann", "fraud_Heller, Gutmann and Zieme", "fraud_Lind-Buckridge",
             "fraud_Kutch, Hermiston and Farrell", "fraud_Keeling-Crist", "fraud_Stroman, Hudson and Erdman"]


def rows(split: str, n_per_card: int = 40, seed: int = 7) -> list[list[str]]:
    rnd = random.Random(f"{seed}-{split}")
    start = datetime(2019, 1, 1) if split == "train" else datetime(2020, 6, 21)
    out: list[list[str]] = []

    def add(card, ts, merchant, category, amount, is_fraud):
        idx = len(out)
        trans_num = f"{split[:2]}{idx:030x}"
        out.append([
            str(idx), ts.strftime("%Y-%m-%d %H:%M:%S"), card[0], merchant, category, f"{amount:.2f}", card[1],
            card[2], card[3], card[4], card[5], card[6], card[7], str(card[8]), str(card[9]), str(card[10]),
            card[11], card[12], trans_num, str(int(ts.timestamp()) - 220_000_000),
            f"{card[8] + rnd.uniform(-1, 1):.6f}", f"{card[9] + rnd.uniform(-1, 1):.6f}", "1" if is_fraud else "0",
        ])

    for card in CARDS:
        ts = start + timedelta(hours=rnd.randint(0, 48))
        for _ in range(n_per_card):
            ts += timedelta(hours=rnd.randint(4, 60), minutes=rnd.randint(0, 59))
            category, mean = rnd.choice(CATEGORIES)
            add(card, ts.replace(hour=rnd.randint(7, 21)), rnd.choice(MERCHANTS), category,
                max(1.0, rnd.gauss(mean, mean / 3)), False)

    # Fraud burst on the first card: late-night, high-value online purchases in a short window
    burst = start + timedelta(days=20, hours=23)
    for k in range(4):
        add(CARDS[0], burst + timedelta(minutes=7 * k), MERCHANTS[k], "shopping_net", 900 + 50 * k, True)
    return out


def write_csv(path: Path, split: str) -> int:
    data = rows(split)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(HEADER)
        writer.writerows(data)
    return len(data)
