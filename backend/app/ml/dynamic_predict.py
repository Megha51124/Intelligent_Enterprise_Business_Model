"""Dynamic delay prediction and explainability. Owner: Liza."""

import json
from functools import lru_cache

import joblib
import pandas as pd

from app.ml.train_dynamic import (
    ARTIFACT_DIR,
    MODEL_FEATURES,
    prepare_dynamic_dataset,
)


MODEL_PATH = ARTIFACT_DIR / "dynamic_delay_model.joblib"

METRICS_PATH = ARTIFACT_DIR / "dynamic_model_metrics.json"

REFERENCE_PATH = ARTIFACT_DIR / "dynamic_reference.json"


@lru_cache(maxsize=1)
def load_dynamic_model():

    return joblib.load(MODEL_PATH)


@lru_cache(maxsize=1)
def load_dynamic_metrics():

    with open(METRICS_PATH, "r", encoding="utf-8") as file:
        return json.load(file)


def create_reference():

    X_train, _, _, _ = prepare_dynamic_dataset()

    reference = {}

    for column in MODEL_FEATURES:

        if pd.api.types.is_numeric_dtype(X_train[column]):

            reference[column] = float(
                X_train[column].median()
            )

        else:

            reference[column] = str(
                X_train[column].mode().iloc[0]
            )

    with open(
        REFERENCE_PATH,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(reference, file, indent=4)

    return reference


@lru_cache(maxsize=1)
def load_reference():

    with open(
        REFERENCE_PATH,
        "r",
        encoding="utf-8",
    ) as file:

        return json.load(file)


def explain_prediction(model, features, probability):

    reference = load_reference()

    changed_records = []

    for feature in MODEL_FEATURES:

        modified = features.copy()

        modified[feature] = reference[feature]

        changed_records.append(modified)

    modified_data = pd.DataFrame(
        changed_records,
        columns=MODEL_FEATURES,
    )

    modified_probabilities = (
        model.predict_proba(modified_data)[:, 1]
    )

    factors = []

    for feature, modified_probability in zip(
        MODEL_FEATURES,
        modified_probabilities,
        strict=True,
    ):

        difference = (
            probability - float(modified_probability)
        )

        factors.append({
            "feature": feature,
            "reference_value": reference[feature],
            "score_difference": round(
                difference * 100,
                2,
            ),
            "direction": (
                "increases_delay_score"
                if difference > 0
                else "decreases_delay_score"
                if difference < 0
                else "no_change"
            ),
        })

    factors.sort(
        key=lambda item: abs(item["score_difference"]),
        reverse=True,
    )

    return factors[:5]


def predict_dynamic(features: dict):

    missing = set(MODEL_FEATURES) - set(features)
    unexpected = set(features) - set(MODEL_FEATURES)

    if missing:
        raise ValueError(
            f"Missing features: {sorted(missing)}"
        )

    if unexpected:
        raise ValueError(
            f"Unexpected features: {sorted(unexpected)}"
        )

    model = load_dynamic_model()

    metrics = load_dynamic_metrics()

    input_data = pd.DataFrame(
        [features],
        columns=MODEL_FEATURES,
    )

    prediction = int(
        model.predict(input_data)[0]
    )

    probability = float(
        model.predict_proba(input_data)[0][1]
    )

    return {
        "prediction": (
            "delayed"
            if prediction == 1
            else "on_time"
        ),

        "delay_probability": round(probability, 4),

        "delay_risk_percentage": round(
            probability * 100,
            2,
        ),

        "model_name": metrics["model_name"],

        "model_version": metrics["model_version"],

        "prediction_stage": metrics["prediction_stage"],

        "risk_factors": explain_prediction(
            model,
            features,
            probability,
        ),

        "explanation_method": (
            "Single-feature perturbation against "
            "training median or mode"
        ),

        "limitations": metrics["limitations"],
    }


if __name__ == "__main__":

    create_reference()

    _, X_test, _, _ = prepare_dynamic_dataset()

    sample = X_test.iloc[0].to_dict()

    result = predict_dynamic(sample)

    print(json.dumps(result, indent=4))