"""Delay prediction and model explainability. Owner: Liza."""

import json
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd

from app.ml.data_preparation import BASE_DIR, FEATURES


ARTIFACT_DIR = BASE_DIR / "artifacts"

MODEL_PATH = (
    ARTIFACT_DIR / "delay_prediction_model.joblib"
)

METRICS_PATH = (
    ARTIFACT_DIR / "model_metrics.json"
)


@lru_cache(maxsize=1)
def load_model():

    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            "Trained model not found. Run the training script first."
        )

    return joblib.load(MODEL_PATH)


@lru_cache(maxsize=1)
def load_metrics():

    with open(
        METRICS_PATH,
        "r",
        encoding="utf-8",
    ) as file:

        return json.load(file)


def explain_prediction(model, input_data):

    preprocessor = model.named_steps["preprocessor"]

    classifier = model.named_steps["model"]

    transformed = preprocessor.transform(input_data)

    if hasattr(transformed, "toarray"):
        transformed = transformed.toarray()

    transformed = np.asarray(transformed)

    feature_names = (
        preprocessor.get_feature_names_out()
    )

    # Logistic Regression supports coefficient-based
    # explanations for an individual prediction.
    if not hasattr(classifier, "coef_"):
        return []

    contributions = (
        transformed[0] * classifier.coef_[0]
    )

    explanations = []

    for feature, contribution in zip(
        feature_names,
        contributions,
        strict=True,
    ):

        contribution = float(contribution)

        if abs(contribution) < 0.000001:
            continue

        explanations.append({
            "feature": feature.split("__", 1)[-1],
            "contribution": round(contribution, 4),
            "direction": (
                "increases_delay_score"
                if contribution > 0
                else "decreases_delay_score"
            ),
        })

    explanations.sort(
        key=lambda item: abs(item["contribution"]),
        reverse=True,
    )

    return explanations[:5]


def predict_delay(features: dict):

    missing = set(FEATURES) - set(features)
    unexpected = set(features) - set(FEATURES)

    if missing:
        raise ValueError(
            f"Missing features: {sorted(missing)}"
        )

    if unexpected:
        raise ValueError(
            f"Unexpected features: {sorted(unexpected)}"
        )

    model = load_model()

    metrics = load_metrics()

    input_data = pd.DataFrame(
        [features],
        columns=FEATURES,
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

        "risk_factors": explain_prediction(
            model,
            input_data,
        ),

        "limitation": metrics["limitation"],
    }


if __name__ == "__main__":

    sample_project = {
        "Project_Type": "IT",
        "Team_Size": 12,
        "Estimated_Timeline_Months": 17,
        "Complexity_Score": 7.54,
        "Methodology_Used": "Scrum",
        "Team_Experience_Level": "Mixed",
        "External_Dependencies_Count": 5,
        "Requirement_Stability": "Moderate",
        "Priority_Level": "Critical",
        "Project_Budget_USD": 1427830.63,
    }

    result = predict_delay(sample_project)

    print(json.dumps(result, indent=4))