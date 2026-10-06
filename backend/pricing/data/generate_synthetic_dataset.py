"""
Generates a synthetic, domain-informed training set standing in for the
real data your scope doc names (Punjab Agriculture Dept Mandi reports, the
CID dataset at github.com/bhuiyanmobasshir94/CID).

**Why synthetic, and how to replace it:** the CID dataset's metadata CSV
is hosted on an S3 bucket (cid-21.s3.amazonaws.com), which this build
environment's network policy doesn't allow outbound requests to — only a
fixed allowlist of package registries and github.com itself. The
dataset's own README (fetched via raw.githubusercontent.com, which *is*
reachable) confirms the CSV isn't committed to the git repo, only linked
from S3: https://github.com/bhuiyanmobasshir94/CID

To swap in the real thing once you can download it yourself:
1. `wget https://cid-21.s3.amazonaws.com/dataset.csv -O pricing/data/real_training_data.csv`
2. Rename/remap its columns to match the schema below (animal_type,
   breed, age_months, weight_kg, purpose, location, month, price) —
   the CID columns are (sex, color, breed, feed, age, teeth, height,
   weight, price, size); you'll need to derive `purpose`/`location`/
   `month`, which aren't in CID, from your own Mandi report data or drop
   those features and retrain with a smaller feature set.
3. `python manage.py train_price_model --csv pricing/data/real_training_data.csv`

**What the synthetic data actually encodes** (not random noise — a
domain-informed generator, so the RandomForestRegressor trained on it
learns a real, defensible signal rather than fitting to nothing):
- A base price per animal type (camels and buffalo priced higher than
  goats/sheep, matching real Pakistani livestock market ordering).
- Price scaling with weight (roughly linear per animal type) and a
  peaking-then-plateauing effect for age (young animals cheaper, very old
  animals discounted for breeding/dairy value).
- A ~15-20% Qurbani-season premium for listings in the two months before
  Eid-ul-Adha, and a purpose premium for breeding stock.
- A location cost-of-living multiplier across a handful of representative
  Pakistani cities/regions.
- Gaussian noise on top, so the model has to learn a distribution, not
  memorize a formula — same reason real Mandi price data is noisy.
"""

import csv
import random
from pathlib import Path

ANIMAL_BASE_PRICE = {
    "COW": 120_000,
    "BUFFALO": 180_000,
    "GOAT": 25_000,
    "SHEEP": 22_000,
    "CAMEL": 250_000,
    "OTHER": 60_000,
}

ANIMAL_WEIGHT_PER_KG = {
    "COW": 550,
    "BUFFALO": 650,
    "GOAT": 900,
    "SHEEP": 850,
    "CAMEL": 400,
    "OTHER": 300,
}

PURPOSE_MULTIPLIER = {
    "DAIRY": 1.05,
    "MEAT": 1.0,
    "BREEDING": 1.25,
    "QURBANI": 1.10,
}

LOCATION_MULTIPLIER = {
    "Lahore": 1.15,
    "Karachi": 1.20,
    "Islamabad": 1.18,
    "Faisalabad": 1.05,
    "Multan": 1.0,
    "Peshawar": 0.95,
    "Quetta": 0.9,
    "Rawalpindi": 1.10,
    "Hyderabad": 1.0,
    "Gujranwala": 1.02,
}

QURBANI_MONTHS = {5, 6}  # approx. two months before Eid-ul-Adha in a typical year


def _age_multiplier(animal_type: str, age_months: int) -> float:
    # Rises to a peak around prime market age, then tapers — a 3-month-old
    # calf and a 15-year-old cow are both worth less than a healthy
    # 2-3 year old, for different reasons (immature vs. past prime).
    peak = {"COW": 30, "BUFFALO": 36, "GOAT": 14, "SHEEP": 12, "CAMEL": 48, "OTHER": 24}[animal_type]
    distance = abs(age_months - peak)
    return max(0.55, 1.0 - (distance / (peak * 3.0)))


def generate_row(rng: random.Random) -> dict:
    animal_type = rng.choice(list(ANIMAL_BASE_PRICE.keys()))
    purpose = rng.choice(list(PURPOSE_MULTIPLIER.keys()))
    location = rng.choice(list(LOCATION_MULTIPLIER.keys()))
    month = rng.randint(1, 12)

    age_ranges = {
        "COW": (6, 96), "BUFFALO": (6, 108), "GOAT": (3, 60),
        "SHEEP": (3, 48), "CAMEL": (12, 180), "OTHER": (6, 72),
    }
    lo, hi = age_ranges[animal_type]
    age_months = rng.randint(lo, hi)

    weight_ranges = {
        "COW": (150, 500), "BUFFALO": (200, 600), "GOAT": (15, 60),
        "SHEEP": (15, 55), "CAMEL": (300, 700), "OTHER": (50, 300),
    }
    wlo, whi = weight_ranges[animal_type]
    weight_kg = round(rng.uniform(wlo, whi), 1)

    base = ANIMAL_BASE_PRICE[animal_type]
    per_kg = ANIMAL_WEIGHT_PER_KG[animal_type]
    price = base + weight_kg * per_kg
    price *= _age_multiplier(animal_type, age_months)
    price *= PURPOSE_MULTIPLIER[purpose]
    price *= LOCATION_MULTIPLIER[location]
    if month in QURBANI_MONTHS:
        price *= rng.uniform(1.12, 1.20)

    # Gaussian noise (~8% std dev) — real market prices vary for reasons
    # no tabular feature captures (individual animal condition, haggling,
    # a buyer's urgency that day).
    price *= max(0.5, rng.gauss(1.0, 0.08))

    return {
        "animal_type": animal_type,
        "age_months": age_months,
        "weight_kg": weight_kg,
        "purpose": purpose,
        "location": location,
        "month": month,
        "price": round(price, -2),  # nearest 100 PKR, matching how Mandi prices are actually quoted
    }


def generate_dataset(n_rows: int = 4000, seed: int = 42, out_path: str | Path | None = None) -> Path:
    rng = random.Random(seed)
    out_path = Path(out_path) if out_path else Path(__file__).parent / "synthetic_training_data.csv"

    rows = [generate_row(rng) for _ in range(n_rows)]

    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["animal_type", "age_months", "weight_kg", "purpose", "location", "month", "price"])
        writer.writeheader()
        writer.writerows(rows)

    return out_path


if __name__ == "__main__":
    path = generate_dataset()
    print(f"Wrote synthetic dataset to {path}")
