"""
Trains PeakPilot's ML recommendation models:

1. Regression model -> predicts daily target_calories
2. Classification model -> predicts workout_intensity (Low/Moderate/High)

For each task several candidate algorithms are trained on the same split.
The best one on the held-out test set is saved, and every candidate's
score is recorded in metrics.json so the comparison is visible in the app.
Models are saved compressed and kept small so they fit on free hosting
(512 MB RAM).

Both models are trained on ml/dataset/fitness_dataset.csv (see
ml/training/generate_dataset.py). Trained artifacts + a fitted
preprocessing encoder are saved to ml/saved_models/, and accuracy
metrics are written to ml/saved_models/metrics.json so the app can
display them (see ml/accuracy.py and routes/ml_routes.py).

Run (from the backend/ directory):
    python -m ml.training.train_models
"""

import os
import json
import joblib
import numpy as np
import pandas as pd

from sklearn.model_selection import train_test_split
from sklearn.ensemble import (
    RandomForestRegressor,
    RandomForestClassifier,
    HistGradientBoostingRegressor,
    HistGradientBoostingClassifier,
)
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.preprocessing import OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.metrics import (
    mean_absolute_error,
    r2_score,
    accuracy_score,
    f1_score,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATASET_PATH = os.path.join(BASE_DIR, "dataset", "fitness_dataset.csv")
MODELS_DIR = os.path.join(BASE_DIR, "saved_models")

NUMERIC_FEATURES = ["age", "height", "weight", "goal_weight", "workout_days", "sleep", "water"]
CATEGORICAL_FEATURES = ["gender", "goal", "activity"]

RANDOM_STATE = 42


def build_preprocessor():
    return ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
        ],
        remainder="passthrough",
    )


def _scaled_preprocessor():
    """Linear models need scaled numeric features; trees do not."""
    return ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
            ("num", StandardScaler(), NUMERIC_FEATURES),
        ],
    )


def calorie_candidates():
    return {
        "LinearRegression": (_scaled_preprocessor, LinearRegression()),
        "RandomForestRegressor": (build_preprocessor, RandomForestRegressor(
            n_estimators=100, max_depth=10, random_state=RANDOM_STATE, n_jobs=-1,
        )),
        "HistGradientBoostingRegressor": (build_preprocessor, HistGradientBoostingRegressor(
            random_state=RANDOM_STATE,
        )),
    }


def intensity_candidates():
    return {
        "LogisticRegression": (_scaled_preprocessor, LogisticRegression(
            max_iter=2000, class_weight="balanced",
        )),
        "RandomForestClassifier": (build_preprocessor, RandomForestClassifier(
            n_estimators=150, max_depth=10, random_state=RANDOM_STATE, n_jobs=-1,
            class_weight="balanced",
        )),
        "HistGradientBoostingClassifier": (build_preprocessor, HistGradientBoostingClassifier(
            random_state=RANDOM_STATE, class_weight="balanced",
        )),
    }


def train_calorie_model(X_train, X_test, y_train, y_test):
    results, best = [], None

    for name, (preprocessor, model) in calorie_candidates().items():
        pipeline = Pipeline(steps=[("preprocess", preprocessor()), ("model", model)])
        pipeline.fit(X_train, y_train)
        predictions = pipeline.predict(X_test)

        score = {
            "type": name,
            "mae": round(float(mean_absolute_error(y_test, predictions)), 2),
            "r2_score": round(float(r2_score(y_test, predictions)), 4),
        }
        results.append(score)

        if best is None or score["r2_score"] > best[1]["r2_score"]:
            best = (pipeline, score)

    pipeline, score = best
    return pipeline, {**score, "test_samples": int(len(y_test)), "candidates": results}


def train_intensity_model(X_train, X_test, y_train, y_test):
    results, best = [], None

    for name, (preprocessor, model) in intensity_candidates().items():
        pipeline = Pipeline(steps=[("preprocess", preprocessor()), ("model", model)])
        pipeline.fit(X_train, y_train)
        predictions = pipeline.predict(X_test)

        score = {
            "type": name,
            "accuracy": round(float(accuracy_score(y_test, predictions)), 4),
            "f1_macro": round(float(f1_score(y_test, predictions, average="macro")), 4),
        }
        results.append(score)

        if best is None or score["f1_macro"] > best[1]["f1_macro"]:
            best = (pipeline, score)

    pipeline, score = best
    return pipeline, {
        **score,
        "test_samples": int(len(y_test)),
        "classes": sorted(pd.unique(y_test).tolist()),
        "candidates": results,
    }


def main():
    if not os.path.exists(DATASET_PATH):
        raise FileNotFoundError(
            f"Dataset not found at {DATASET_PATH}. "
            "Run `python -m ml.training.generate_dataset` first."
        )

    df = pd.read_csv(DATASET_PATH)

    feature_cols = NUMERIC_FEATURES + CATEGORICAL_FEATURES
    X = df[feature_cols]

    # ---- Calorie regression model ----
    y_calories = df["target_calories"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y_calories, test_size=0.2, random_state=RANDOM_STATE
    )

    calorie_pipeline, calorie_metrics = train_calorie_model(
        X_train, X_test, y_train, y_test
    )

    # ---- Workout intensity classification model ----
    y_intensity = df["workout_intensity"]

    X_train2, X_test2, y_train2, y_test2 = train_test_split(
        X, y_intensity, test_size=0.2, random_state=RANDOM_STATE, stratify=y_intensity
    )

    intensity_pipeline, intensity_metrics = train_intensity_model(
        X_train2, X_test2, y_train2, y_test2
    )

    os.makedirs(MODELS_DIR, exist_ok=True)

    joblib.dump(calorie_pipeline, os.path.join(MODELS_DIR, "calorie_model.joblib"), compress=3)
    joblib.dump(intensity_pipeline, os.path.join(MODELS_DIR, "intensity_model.joblib"), compress=3)

    import sklearn

    metrics = {
        "calorie_model": calorie_metrics,
        "intensity_model": intensity_metrics,
        "sklearn_version": sklearn.__version__,
        "feature_columns": feature_cols,
        "training_samples": int(len(df)),
    }

    with open(os.path.join(MODELS_DIR, "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2)

    print(json.dumps(metrics, indent=2))
    print(f"\nModels saved to {MODELS_DIR}")


if __name__ == "__main__":
    main()