"""Project delay prediction training pipeline. Owner: Liza."""

import json

import joblib
import pandas as pd
import sklearn

from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    classification_report,
)
from sklearn.model_selection import (
    train_test_split,
    StratifiedKFold,
    cross_validate,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.ml.data_preparation import BASE_DIR, FEATURES


DATA_PATH = (
    BASE_DIR
    / "data"
    / "processed"
    / "project_training_data.csv"
)

ARTIFACT_DIR = BASE_DIR / "artifacts"

RANDOM_STATE = 42


NUMERICAL_FEATURES = [
    "Team_Size",
    "Estimated_Timeline_Months",
    "Complexity_Score",
    "External_Dependencies_Count",
    "Project_Budget_USD",
]


CATEGORICAL_FEATURES = [
    "Project_Type",
    "Methodology_Used",
    "Team_Experience_Level",
    "Requirement_Stability",
    "Priority_Level",
]


def create_preprocessor():

    numerical_pipeline = Pipeline([
        (
            "imputer",
            SimpleImputer(strategy="median"),
        ),
        (
            "scaler",
            StandardScaler(),
        ),
    ])

    categorical_pipeline = Pipeline([
        (
            "imputer",
            SimpleImputer(strategy="most_frequent"),
        ),
        (
            "encoder",
            OneHotEncoder(handle_unknown="ignore"),
        ),
    ])

    return ColumnTransformer([
        (
            "numerical",
            numerical_pipeline,
            NUMERICAL_FEATURES,
        ),
        (
            "categorical",
            categorical_pipeline,
            CATEGORICAL_FEATURES,
        ),
    ])


def create_models():

    return {
        "DummyClassifier": DummyClassifier(
            strategy="prior",
        ),

        "LogisticRegression": LogisticRegression(
            max_iter=1000,
            random_state=RANDOM_STATE,
        ),

        "RandomForest": RandomForestClassifier(
            n_estimators=200,
            max_depth=8,
            min_samples_leaf=5,
            random_state=RANDOM_STATE,
            n_jobs=-1,
        ),
    }


def evaluate_model(model, X_test, y_test):

    predictions = model.predict(X_test)

    probabilities = model.predict_proba(X_test)[:, 1]

    return {
        "accuracy": float(
            accuracy_score(y_test, predictions)
        ),
        "precision": float(
            precision_score(
                y_test,
                predictions,
                zero_division=0,
            )
        ),
        "recall": float(
            recall_score(
                y_test,
                predictions,
                zero_division=0,
            )
        ),
        "f1_score": float(
            f1_score(
                y_test,
                predictions,
                zero_division=0,
            )
        ),
        "roc_auc": float(
            roc_auc_score(y_test, probabilities)
        ),
        "average_precision": float(
            average_precision_score(
                y_test,
                probabilities,
            )
        ),
        "brier_score": float(
            brier_score_loss(
                y_test,
                probabilities,
            )
        ),
        "confusion_matrix": confusion_matrix(
            y_test,
            predictions,
        ).tolist(),
    }


def main():

    print("\n--- LOADING DATASET ---")

    data = pd.read_csv(DATA_PATH)

    X = data[FEATURES]
    y = data["Delayed"]

    print("Input shape:", X.shape)
    print("Target shape:", y.shape)

    # Keep 20% of the dataset unseen until final evaluation.
    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.20,
        random_state=RANDOM_STATE,
        stratify=y,
    )

    print("\n--- DATA SPLIT ---")
    print("Training records:", len(X_train))
    print("Testing records:", len(X_test))

    cv = StratifiedKFold(
        n_splits=5,
        shuffle=True,
        random_state=RANDOM_STATE,
    )

    models = create_models()

    pipelines = {}
    cv_results = {}

    print("\n--- MODEL COMPARISON ---")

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
                "roc_auc": "roc_auc",
                "f1": "f1",
                "accuracy": "accuracy",
            },
            n_jobs=1,
        )

        cv_results[name] = {
            "roc_auc_mean": float(
                scores["test_roc_auc"].mean()
            ),
            "roc_auc_std": float(
                scores["test_roc_auc"].std()
            ),
            "f1_mean": float(
                scores["test_f1"].mean()
            ),
            "accuracy_mean": float(
                scores["test_accuracy"].mean()
            ),
        }

        pipelines[name] = pipeline

        print(f"\nModel: {name}")

        for metric, value in cv_results[name].items():
            print(f"{metric}: {value:.4f}")

    # Select the ML model using training CV results only.
    candidate_models = [
        "LogisticRegression",
        "RandomForest",
    ]

    best_name = max(
        candidate_models,
        key=lambda name: cv_results[name]["roc_auc_mean"],
    )

    best_model = pipelines[best_name]

    print("\n--- SELECTED MODEL ---")
    print(best_name)

    # Retrain the selected pipeline on the full training set.
    best_model.fit(X_train, y_train)

    baseline = pipelines["DummyClassifier"]
    baseline.fit(X_train, y_train)

    test_metrics = evaluate_model(
        best_model,
        X_test,
        y_test,
    )

    baseline_metrics = evaluate_model(
        baseline,
        X_test,
        y_test,
    )

    print("\n--- BASELINE TEST RESULTS ---")
    print(json.dumps(baseline_metrics, indent=4))

    print("\n--- FINAL MODEL TEST RESULTS ---")
    print(json.dumps(test_metrics, indent=4))

    print("\n--- CLASSIFICATION REPORT ---")
    print(
        classification_report(
            y_test,
            best_model.predict(X_test),
            zero_division=0,
        )
    )

    # Evaluate performance specifically on IT projects.
    it_mask = X_test["Project_Type"] == "IT"

    it_metrics = None

    if it_mask.any() and y_test[it_mask].nunique() == 2:

        it_metrics = evaluate_model(
            best_model,
            X_test[it_mask],
            y_test[it_mask],
        )

        print("\n--- IT PROJECT TEST RESULTS ---")
        print(json.dumps(it_metrics, indent=4))

    ARTIFACT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    model_path = (
        ARTIFACT_DIR / "delay_prediction_model.joblib"
    )

    metrics_path = (
        ARTIFACT_DIR / "model_metrics.json"
    )

    joblib.dump(
        best_model,
        model_path,
    )

    report = {
        "model_version": "1.0.0",
        "model_name": best_name,
        "dataset_type": "synthetic",
        "total_records": len(data),
        "training_records": len(X_train),
        "testing_records": len(X_test),
        "features": FEATURES,
        "random_state": RANDOM_STATE,
        "selection_metric": "roc_auc",
        "sklearn_version": sklearn.__version__,
        "cross_validation": cv_results,
        "baseline_test_metrics": baseline_metrics,
        "test_metrics": test_metrics,
        "it_project_test_records": int(it_mask.sum()),
        "it_project_test_metrics": it_metrics,
        "limitation": (
            "Trained using simulated project data. "
            "Real-world predictive accuracy is not established."
        ),
    }

    with open(metrics_path, "w", encoding="utf-8") as file:
        json.dump(
            report,
            file,
            indent=4,
        )

    print("\n--- ARTIFACTS SAVED ---")
    print(model_path)
    print(metrics_path)


if __name__ == "__main__":
    main()