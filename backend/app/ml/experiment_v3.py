"""Dynamic project delay prediction experiments. Owner: Liza."""

import numpy as np

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.model_selection import (
    StratifiedKFold,
    cross_validate,
    train_test_split,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from app.ml.data_preparation import (
    FEATURES,
    load_datasets,
    prepare_dataset,
)

from app.ml.train import (
    NUMERICAL_FEATURES,
    CATEGORICAL_FEATURES,
)

from app.ml.experiment_v2 import (
    EXTRA_NUMERICAL,
    EXTRA_CATEGORICAL,
)


def safe_ratio(numerator, denominator):

    return numerator / denominator.replace(0, np.nan)


def main():

    raw, summary, monthly = load_datasets()

    projects = prepare_dataset(raw, summary)

    # Keep the original test projects excluded.
    train_ids, _, _, _ = train_test_split(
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

    monthly = monthly.sort_values(
        ["Project_ID", "Month"]
    ).copy()

    # Calculate cumulative values using only current
    # and preceding monthly records.
    for column in ["PV", "EV", "AC"]:

        monthly[f"Cumulative_{column}"] = (
            monthly.groupby("Project_ID")[column]
            .cumsum()
        )

    results = []

    for stage in [0.25, 0.50, 0.75]:

        staged_projects = projects.copy()

        staged_projects["Snapshot_Month"] = (
            staged_projects["Estimated_Timeline_Months"]
            .mul(stage)
            .astype(int)
            .clip(lower=1)
        )

        snapshots = monthly.merge(
            staged_projects[
                ["Project_ID", "Snapshot_Month"]
            ],
            on="Project_ID",
        )

        snapshots = snapshots.loc[
            snapshots["Month"] == snapshots["Snapshot_Month"]
        ]

        # Evaluate only projects still active at the end
        # of the selected snapshot month.
        # Actual duration is NOT included as a model feature.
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

        data = staged_projects.merge(
            snapshots,
            on="Project_ID",
            validate="one_to_one",
        )

        # Cumulative performance features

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

        performance_features = [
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

        data = data.loc[
            data["Project_ID"].isin(train_ids)
        ].copy()

        selected_features = (
            FEATURES
            + extra_features
            + performance_features
        )

        data.replace(
            [np.inf, -np.inf],
            np.nan,
            inplace=True,
        )

        X = data[selected_features]
        y = data["Delayed"]

        numerical = (
            NUMERICAL_FEATURES
            + EXTRA_NUMERICAL
            + performance_features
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

        pipeline = Pipeline([
            ("preprocessor", preprocessor),
            ("model", model),
        ])

        cv = StratifiedKFold(
            n_splits=5,
            shuffle=True,
            random_state=42,
        )

        scores = cross_validate(
            pipeline,
            X,
            y,
            cv=cv,
            scoring={
                "accuracy": "accuracy",
                "f1": "f1",
                "roc_auc": "roc_auc",
            },
            n_jobs=2,
        )

        result = {
            "stage": f"{stage * 100:.0f}%",
            "records": len(X),
            "features": X.shape[1],
            "accuracy": scores["test_accuracy"].mean(),
            "f1": scores["test_f1"].mean(),
            "roc_auc": scores["test_roc_auc"].mean(),
        }

        results.append(result)

        print("\n--- PROJECT STAGE ---")
        print(f"Timeline elapsed: {result['stage']}")
        print("Training records:", result["records"])
        print("Features:", result["features"])
        print(f"Accuracy: {result['accuracy']:.4f}")
        print(f"F1 Score: {result['f1']:.4f}")
        print(f"ROC-AUC: {result['roc_auc']:.4f}")

    print("\n--- ALL EXPERIMENT RESULTS ---")

    for result in results:
        print(result)


if __name__ == "__main__":
    main()