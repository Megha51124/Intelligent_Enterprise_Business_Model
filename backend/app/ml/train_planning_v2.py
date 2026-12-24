"""Improved planning-stage prediction model. Owner: Liza."""

import json

import joblib
import pandas as pd
import sklearn

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (
    RandomForestClassifier,
    HistGradientBoostingClassifier,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import (
    StratifiedKFold,
    cross_validate,
    train_test_split,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import (
    OneHotEncoder,
    StandardScaler,
)

from app.ml.data_preparation import (
    BASE_DIR,
    RAW_DIR,
    FEATURES,
    load_excel_dataset,
    prepare_dataset,
)

from app.ml.train import (
    NUMERICAL_FEATURES,
    CATEGORICAL_FEATURES,
    evaluate_model,
)

from app.ml.experiment_v2 import (
    EXTRA_NUMERICAL,
    EXTRA_CATEGORICAL,
)


ARTIFACT_DIR = BASE_DIR / "artifacts"

ALL_FEATURES = (
    FEATURES
    + EXTRA_NUMERICAL
    + EXTRA_CATEGORICAL
)


def prepare_planning_dataset():

    raw = pd.read_csv(
        RAW_DIR / "project_risk_raw_dataset.csv",
        keep_default_na=False,
        na_values=[""],
    )

    summary = load_excel_dataset(
        RAW_DIR
        / "project_delay_cost_overrun_summary_final.csv.xlsx"
    )

    data = prepare_dataset(raw, summary)

    extra = EXTRA_NUMERICAL + EXTRA_CATEGORICAL

    data = data.merge(
        raw[["Project_ID"] + extra],
        on="Project_ID",
        validate="one_to_one",
    )

    return data


def create_preprocessor():

    return ColumnTransformer([
        (
            "numerical",
            Pipeline([
                (
                    "imputer",
                    SimpleImputer(strategy="median"),
                ),
                (
                    "scaler",
                    StandardScaler(),
                ),
            ]),
            NUMERICAL_FEATURES + EXTRA_NUMERICAL,
        ),
        (
            "categorical",
            Pipeline([
                (
                    "imputer",
                    SimpleImputer(
                        strategy="most_frequent"
                    ),
                ),
                (
                    "encoder",
                    OneHotEncoder(
                        handle_unknown="ignore",
                        sparse_output=False,
                    ),
                ),
            ]),
            CATEGORICAL_FEATURES + EXTRA_CATEGORICAL,
        ),
    ])


def main():

    data = prepare_planning_dataset()

    X = data[ALL_FEATURES]
    y = data["Delayed"]

    print("\n--- PLANNING DATASET ---")
    print("Projects:", len(data))
    print("Features:", X.shape[1])

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.20,
        random_state=42,
        stratify=y,
    )

    models = {

        "LogisticRegression": LogisticRegression(
            max_iter=1000,
            random_state=42,
        ),

        "RandomForest": RandomForestClassifier(
            n_estimators=300,
            max_depth=8,
            min_samples_leaf=5,
            random_state=42,
            n_jobs=-1,
        ),

        "HistGradientBoosting": HistGradientBoostingClassifier(
            max_iter=200,
            learning_rate=0.05,
            max_leaf_nodes=15,
            min_samples_leaf=20,
            l2_regularization=1.0,
            random_state=42,
            early_stopping=False,
        ),
    }

    cv = StratifiedKFold(
        n_splits=5,
        shuffle=True,
        random_state=42,
    )

    results = {}
    pipelines = {}

    print("\n--- CROSS-VALIDATION ---")

    for name, model in models.items():

        pipeline = Pipeline([
            (
                "preprocessor",
                create_preprocessor(),
            ),
            (
                "model",
                model,
            ),
        ])

        scores = cross_validate(
            pipeline,
            X_train,
            y_train,
            cv=cv,
            scoring={
                "accuracy": "accuracy",
                "f1": "f1",
                "roc_auc": "roc_auc",
            },
        )

        results[name] = {
            "accuracy": float(
                scores["test_accuracy"].mean()
            ),
            "f1": float(
                scores["test_f1"].mean()
            ),
            "roc_auc": float(
                scores["test_roc_auc"].mean()
            ),
        }

        pipelines[name] = pipeline

        print(f"\n{name}")
        print(json.dumps(results[name], indent=4))

    best_name = max(
        results,
        key=lambda name: results[name]["roc_auc"],
    )

    best_model = pipelines[best_name]

    print("\n--- SELECTED MODEL ---")
    print(best_name)

    best_model.fit(X_train, y_train)

    metrics = evaluate_model(
        best_model,
        X_test,
        y_test,
    )

    print("\n--- FINAL TEST RESULTS ---")
    print(json.dumps(metrics, indent=4))

    ARTIFACT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    joblib.dump(
        best_model,
        ARTIFACT_DIR / "planning_v2_model.joblib",
    )

    report = {
        "model_name": best_name,
        "model_version": "1.1.0",
        "dataset_type": "synthetic",
        "feature_count": len(ALL_FEATURES),
        "features": ALL_FEATURES,
        "training_records": len(X_train),
        "testing_records": len(X_test),
        "sklearn_version": sklearn.__version__,
        "cross_validation": results,
        "test_metrics": metrics,
        "excluded_features": [
            "Actual_Duration_Months",
            "Schedule_Delay",
            "Actual_Cost",
            "Cost_Overrun",
            "Risk_Level",
            "Monthly performance features",
        ],
        "limitations": [
            "Trained on simulated project data.",
            "Monthly features excluded due to leakage concerns.",
            "Planning features must be verified as available at prediction time.",
            "Real-world predictive accuracy is not established.",
        ],
    }

    with open(
        ARTIFACT_DIR / "planning_v2_metrics.json",
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(report, file, indent=4)

    print("\n--- MODEL SAVED SUCCESSFULLY ---")


if __name__ == "__main__":
    main()