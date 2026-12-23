"""Final dynamic delay prediction model. Owner: Liza."""

import json

import joblib
import numpy as np
import sklearn

from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from app.ml.data_preparation import (
    BASE_DIR,
    FEATURES,
    load_datasets,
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

PREDICTION_STAGE = 0.75


PERFORMANCE_FEATURES = [
    "SPI_Monthly",
    "CPI_Monthly",
    "Cumulative_SPI",
    "Cumulative_CPI",
    "Planned_Progress",
    "Actual_Progress",
    "Budget_Consumed",
    "Progress_Gap",
    "Timeline_Elapsed",
]


MODEL_FEATURES = (
    FEATURES
    + EXTRA_NUMERICAL
    + EXTRA_CATEGORICAL
    + PERFORMANCE_FEATURES
)


def safe_ratio(numerator, denominator):

    return numerator / denominator.replace(0, np.nan)


def prepare_dynamic_dataset():

    raw, summary, monthly = load_datasets()

    projects = prepare_dataset(raw, summary)

    train_ids, test_ids, _, _ = train_test_split(
        projects["Project_ID"],
        projects["Delayed"],
        test_size=0.20,
        random_state=42,
        stratify=projects["Delayed"],
    )

    extra_features = (
        EXTRA_NUMERICAL + EXTRA_CATEGORICAL
    )

    projects = projects.merge(
        raw[["Project_ID"] + extra_features],
        on="Project_ID",
        validate="one_to_one",
    )

    projects["Snapshot_Month"] = (
        projects["Estimated_Timeline_Months"]
        .mul(PREDICTION_STAGE)
        .astype(int)
        .clip(lower=1)
    )

    monthly = monthly.sort_values(
        ["Project_ID", "Month"]
    ).copy()

    for column in ["PV", "EV", "AC"]:

        monthly[f"Cumulative_{column}"] = (
            monthly.groupby("Project_ID")[column]
            .cumsum()
        )

    snapshots = monthly.merge(
        projects[["Project_ID", "Snapshot_Month"]],
        on="Project_ID",
    )

    snapshots = snapshots.loc[
        snapshots["Month"] == snapshots["Snapshot_Month"]
    ]

    # Only include projects still active at the snapshot.
    snapshots = snapshots.loc[
        snapshots["Actual_Duration_Months"]
        > snapshots["Month"]
    ]

    snapshots = snapshots[
        [
            "Project_ID",
            "SPI_Monthly",
            "CPI_Monthly",
            "Cumulative_PV",
            "Cumulative_EV",
            "Cumulative_AC",
        ]
    ]

    data = projects.merge(
        snapshots,
        on="Project_ID",
        validate="one_to_one",
    )

    data["Cumulative_SPI"] = safe_ratio(
        data["Cumulative_EV"],
        data["Cumulative_PV"],
    )

    data["Cumulative_CPI"] = safe_ratio(
        data["Cumulative_EV"],
        data["Cumulative_AC"],
    )

    data["Planned_Progress"] = safe_ratio(
        data["Cumulative_PV"],
        data["Project_Budget_USD"],
    )

    data["Actual_Progress"] = safe_ratio(
        data["Cumulative_EV"],
        data["Project_Budget_USD"],
    )

    data["Budget_Consumed"] = safe_ratio(
        data["Cumulative_AC"],
        data["Project_Budget_USD"],
    )

    data["Progress_Gap"] = (
        data["Actual_Progress"]
        - data["Planned_Progress"]
    )

    data["Timeline_Elapsed"] = safe_ratio(
        data["Snapshot_Month"],
        data["Estimated_Timeline_Months"],
    )

    data.replace(
        [np.inf, -np.inf],
        np.nan,
        inplace=True,
    )

    train_data = data.loc[
        data["Project_ID"].isin(train_ids)
    ]

    test_data = data.loc[
        data["Project_ID"].isin(test_ids)
    ]

    return (
        train_data[MODEL_FEATURES],
        test_data[MODEL_FEATURES],
        train_data["Delayed"],
        test_data["Delayed"],
    )


def create_pipeline():

    numerical = (
        NUMERICAL_FEATURES
        + EXTRA_NUMERICAL
        + PERFORMANCE_FEATURES
    )

    categorical = (
        CATEGORICAL_FEATURES
        + EXTRA_CATEGORICAL
    )

    preprocessor = ColumnTransformer([
        (
            "numerical",
            SimpleImputer(strategy="median"),
            numerical,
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
            categorical,
        ),
    ])

    model = HistGradientBoostingClassifier(
        min_samples_leaf=10,
        max_leaf_nodes=15,
        max_iter=300,
        max_depth=None,
        learning_rate=0.05,
        l2_regularization=1.0,
        random_state=42,
        early_stopping=False,
    )

    return Pipeline([
        ("preprocessor", preprocessor),
        ("model", model),
    ])


def main():

    X_train, X_test, y_train, y_test = (
        prepare_dynamic_dataset()
    )

    print("\n--- FINAL DYNAMIC DATASET ---")
    print("Training samples:", len(X_train))
    print("Testing samples:", len(X_test))
    print("Features:", X_train.shape[1])

    print("\n--- TRAINING FINAL MODEL ---")

    pipeline = create_pipeline()

    pipeline.fit(X_train, y_train)

    print("\n--- FINAL TEST RESULTS ---")

    metrics = evaluate_model(
        pipeline,
        X_test,
        y_test,
    )

    print(json.dumps(metrics, indent=4))

    baseline = DummyClassifier(strategy="prior")

    baseline_train = np.zeros((len(y_train), 1))
    baseline_test = np.zeros((len(y_test), 1))

    baseline.fit(baseline_train, y_train)

    baseline_metrics = evaluate_model(
        baseline,
        baseline_test,
        y_test,
    )

    print("\n--- BASELINE TEST RESULTS ---")
    print(json.dumps(baseline_metrics, indent=4))

    ARTIFACT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    model_path = (
        ARTIFACT_DIR / "dynamic_delay_model.joblib"
    )

    joblib.dump(pipeline, model_path)

    report = {
        "model_name": "HistGradientBoostingClassifier",
        "model_version": "2.0.0",
        "prediction_stage": PREDICTION_STAGE,
        "dataset_type": "synthetic",
        "training_records": len(X_train),
        "testing_records": len(X_test),
        "features": MODEL_FEATURES,
        "feature_count": len(MODEL_FEATURES),
        "sklearn_version": sklearn.__version__,
        "test_metrics": metrics,
        "baseline_test_metrics": baseline_metrics,
        "limitations": [
            "Trained on simulated project data.",
            "Requires progress information around 75% of the planned timeline.",
            "Only applicable to projects still active at the snapshot.",
            "Real-world accuracy is not established.",
            "The simulation process may encode knowledge of final project outcomes.",
        ],
    }

    metrics_path = (
        ARTIFACT_DIR / "dynamic_model_metrics.json"
    )

    with open(
        metrics_path,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(report, file, indent=4)

    print("\n--- MODEL SAVED SUCCESSFULLY ---")
    print(model_path)
    print(metrics_path)


if __name__ == "__main__":
    main()