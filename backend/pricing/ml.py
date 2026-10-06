"""
AI Price Prediction Engine (scope doc 6.4): "a supervised machine
learning model (Random Forest Regressor) to predict the fair market price
of a listed animal... Display the predicted fair price range alongside
each listing."

Same provider-abstraction shape as vet/video.py and chatbot/provider.py:
a real, working implementation (RandomForestPredictor) plus a disclosed
fallback (HeuristicPredictor) for when no trained model file exists yet,
selected automatically by get_predictor() — never a hard failure, never a
silently-fabricated confident number.
"""

import glob
import logging
import os
from pathlib import Path

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

logger = logging.getLogger(__name__)

MODEL_DIR = Path(__file__).parent / "model_data"
CATEGORICAL_FEATURES = ["animal_type", "purpose", "location"]
NUMERIC_FEATURES = ["age_months", "weight_kg", "month"]
ALL_FEATURES = CATEGORICAL_FEATURES + NUMERIC_FEATURES


def build_pipeline() -> Pipeline:
    preprocessor = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
        ],
        remainder="passthrough",  # numeric features pass through unchanged
    )
    model = RandomForestRegressor(
        n_estimators=200,
        max_depth=12,
        min_samples_leaf=4,
        random_state=42,
        n_jobs=-1,
    )
    return Pipeline([("preprocess", preprocessor), ("model", model)])


def train(csv_path: str | Path, out_dir: str | Path | None = None) -> Path:
    """Trains on `csv_path` (columns: animal_type, age_months, weight_kg,
    purpose, location, month, price) and saves a versioned joblib file,
    matching disease_detection's `disease_classifier_<date>.joblib`
    naming convention so both modules are managed the same way."""
    from datetime import date

    df = pd.read_csv(csv_path)
    X = df[ALL_FEATURES]
    y = df["price"]

    pipeline = build_pipeline()
    pipeline.fit(X, y)

    out_dir = Path(out_dir) if out_dir else MODEL_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"price_model_{date.today().isoformat()}.joblib"
    joblib.dump(pipeline, out_path)
    return out_path


class PricePredictor:
    def predict_range(self, features: dict) -> dict:
        """Returns {"predicted_price_min", "predicted_price_max",
        "point_estimate", "model_version", "is_stub_result"}."""
        raise NotImplementedError


class HeuristicPredictor(PricePredictor):
    """
    No trained model file present. Rather than block listing creation or
    return a fabricated ML-sounding number, this uses a transparent,
    documented rule of thumb (Pakistani livestock price-per-kg
    conventions) so the feature is fully wired end-to-end and honestly
    labeled `is_stub_result=True` — the same disclosed-fallback pattern
    as disease_detection's stub classifier and the chatbot's stub provider.
    """

    PRICE_PER_KG = {
        "COW": 550, "BUFFALO": 650, "GOAT": 900,
        "SHEEP": 850, "CAMEL": 400, "OTHER": 300,
    }

    def predict_range(self, features: dict) -> dict:
        weight = float(features.get("weight_kg") or 0)
        per_kg = self.PRICE_PER_KG.get(features.get("animal_type"), 400)
        point = round(weight * per_kg, -2) or 50_000
        return {
            "predicted_price_min": round(point * 0.85, -2),
            "predicted_price_max": round(point * 1.15, -2),
            "point_estimate": point,
            "model_version": "heuristic-v1",
            "is_stub_result": True,
        }


class RandomForestPredictor(PricePredictor):
    def __init__(self, pipeline, version: str):
        self.pipeline = pipeline
        self.version = version

    def predict_range(self, features: dict) -> dict:
        row = pd.DataFrame([{k: features.get(k) for k in ALL_FEATURES}])

        # Point estimate from the full ensemble average (standard
        # .predict()), but the range comes from the spread *across
        # individual trees* — a real confidence interval derived from
        # the forest's own disagreement, not an arbitrary +/-X% band.
        # Wide inter-tree spread (an unusual animal, sparse training
        # coverage for that combination) correctly produces a wider,
        # more honest range instead of false precision.
        forest = self.pipeline.named_steps["model"]
        preprocessed = self.pipeline.named_steps["preprocess"].transform(row)
        tree_predictions = [tree.predict(preprocessed)[0] for tree in forest.estimators_]
        tree_predictions.sort()

        n = len(tree_predictions)
        low_idx = int(n * 0.15)
        high_idx = int(n * 0.85)
        point = float(self.pipeline.predict(row)[0])

        return {
            "predicted_price_min": round(tree_predictions[low_idx], -2),
            "predicted_price_max": round(tree_predictions[high_idx], -2),
            "point_estimate": round(point, -2),
            "model_version": self.version,
            "is_stub_result": False,
        }


def get_predictor() -> PricePredictor:
    matches = sorted(glob.glob(str(MODEL_DIR / "price_model_*.joblib")))
    if not matches:
        logger.info("No trained price model found in %s — using HeuristicPredictor fallback.", MODEL_DIR)
        return HeuristicPredictor()

    latest_path = matches[-1]
    try:
        pipeline = joblib.load(latest_path)
        version = os.path.basename(latest_path).replace(".joblib", "")
        return RandomForestPredictor(pipeline, version)
    except Exception:
        logger.exception("Failed to load price model at %s — falling back to heuristic.", latest_path)
        return HeuristicPredictor()
