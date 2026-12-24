"""Extended features and hyperparameter tuning. Owner: Liza."""

import numpy as np

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.model_selection import (
    StratifiedKFold,
    RandomizedSearchCV,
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


EXTRA_NUMERICAL = [
    "Stakeholder_Count",
    "Past_Similar_Projects",
    "Historical_Risk_Incidents",
    "Geographical_Distribution",
    "Cross_Functional_Dependencies",
    "Integration_Complexity",
    "Vendor_Reliability_Score",
    "Previous_Delivery_Success_Rate",
]


EXTRA_CATEGORICAL = [
    "Technology_Familiarity",
    "Project_Manager_Experience",
    "Org_Process_Maturity",
    "Regulatory_Compliance_Level",
    "Contract_Type",
    "Funding_Source",
]


PERFORMANCE_FEATURES = [
    "SPI_Monthly",
    "CPI_Monthly",
    "Planned_Budget_Ratio",
    "Earned_Budget_Ratio",
    "Spent_Budget_Ratio",
]


def main():

    raw, summary, monthly = load_datasets()

    data = prepare_dataset(raw, summary)

    extra_features = (
        EXTRA_NUMERICAL + EXTRA_CATEGORICAL
    )

    data = data.merge(
        raw[["Project_ID"] + extra_features],
        on="Project_ID",
        validate="one_to_one",
    )

    early = monthly.loc[
        monthly["Month"] == 1,
        [
            "Project_ID",
            "PV",
            "EV",
            "AC",
            "SPI_Monthly",
            "CPI_Monthly",
        ],
    ]

    data = data.merge(
        early,
        on="Project_ID",
        validate="one_to_one",
    )

    if len(data) != len(raw):
        raise ValueError("Missing project records")

    # Feature engineering

    data["Planned_Budget_Ratio"] = (
        data["PV"] / data["Project_Budget_USD"]
    )

    data["Earned_Budget_Ratio"] = (
        data["EV"] / data["Project_Budget_USD"]
    )

    data["Spent_Budget_Ratio"] = (
        data["AC"] / data["Project_Budget_USD"]
    )

    data.replace(
        [np.inf, -np.inf],
        np.nan,
        inplace=True,
    )

    selected_features = (
        FEATURES
        + extra_features
        + PERFORMANCE_FEATURES
    )

    X = data[selected_features]
    y = data["Delayed"]

    X_train, _, y_train, _ = train_test_split(
        X,
        y,
        test_size=0.20,
        random_state=42,
        stratify=y,
    )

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
                    SimpleImputer(strategy="most_frequent"),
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

    pipeline = Pipeline([
        ("preprocessor", preprocessor),
        (
            "model",
            HistGradientBoostingClassifier(
                random_state=42,
                early_stopping=False,
            ),
        ),
    ])

    parameters = {
        "model__max_iter": [100, 200, 300],
        "model__learning_rate": [0.01, 0.05, 0.1],
        "model__max_depth": [3, 5, 7, None],
        "model__max_leaf_nodes": [15, 31, 63],
        "model__min_samples_leaf": [10, 20, 30],
        "model__l2_regularization": [0.0, 0.1, 1.0],
    }

    cv = StratifiedKFold(
        n_splits=5,
        shuffle=True,
        random_state=42,
    )

    search = RandomizedSearchCV(
        estimator=pipeline,
        param_distributions=parameters,
        n_iter=15,
        scoring={
            "accuracy": "accuracy",
            "f1": "f1",
            "roc_auc": "roc_auc",
        },
        refit="roc_auc",
        cv=cv,
        n_jobs=2,
        random_state=42,
        verbose=1,
    )

    print("\n--- EXTENDED DATASET ---")
    print("Projects:", len(data))
    print("Features:", X.shape[1])
    print("Training records:", len(X_train))

    print("\n--- HYPERPARAMETER OPTIMISATION ---")

    search.fit(X_train, y_train)

    best_index = search.best_index_

    print("\n--- BEST PARAMETERS ---")
    print(search.best_params_)

    print("\n--- BEST CV RESULTS ---")

    for metric in ["accuracy", "f1", "roc_auc"]:

        score = search.cv_results_[
            f"mean_test_{metric}"
        ][best_index]

        print(f"{metric}: {score:.4f}")


if __name__ == "__main__":
    main()