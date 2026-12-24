"""Experiment with early project performance features. Owner: Liza."""

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (
    RandomForestClassifier,
    GradientBoostingClassifier,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import (
    StratifiedKFold,
    cross_validate,
    train_test_split,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.ml.data_preparation import (
    FEATURES,
    load_datasets,
    prepare_dataset,
)

from app.ml.train import (
    NUMERICAL_FEATURES,
    CATEGORICAL_FEATURES,
)


def main():

    raw, summary, monthly = load_datasets()

    projects = prepare_dataset(raw, summary)

    # Use only Month 1 information.
    # Never use final project performance to predict delays.
    early = monthly.loc[
        monthly["Month"] == 1,
        [
            "Project_ID",
            "PV",
            "EV",
            "AC",
            "CPI_Monthly",
            "SPI_Monthly",
        ],
    ].copy()

    data = projects.merge(
        early,
        on="Project_ID",
        validate="one_to_one",
    )

    if len(data) != len(projects):
        raise ValueError(
            "Some projects are missing Month 1 data"
        )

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

    new_features = [
        "CPI_Monthly",
        "SPI_Monthly",
        "Planned_Budget_Ratio",
        "Earned_Budget_Ratio",
        "Spent_Budget_Ratio",
    ]

    X = data[FEATURES + new_features]
    y = data["Delayed"]

    # Keep the original test partition out of this experiment.
    X_train, _, y_train, _ = train_test_split(
        X,
        y,
        test_size=0.20,
        random_state=42,
        stratify=y,
    )

    numerical_pipeline = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ])

    categorical_pipeline = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encoder", OneHotEncoder(handle_unknown="ignore")),
    ])

    preprocessor = ColumnTransformer([
        (
            "numerical",
            numerical_pipeline,
            NUMERICAL_FEATURES + new_features,
        ),
        (
            "categorical",
            categorical_pipeline,
            CATEGORICAL_FEATURES,
        ),
    ])

    models = {
        "Logistic Regression": LogisticRegression(
            max_iter=1000,
            random_state=42,
        ),

        "Random Forest": RandomForestClassifier(
            n_estimators=300,
            max_depth=12,
            min_samples_leaf=3,
            random_state=42,
            n_jobs=-1,
        ),

        "Gradient Boosting": GradientBoostingClassifier(
            n_estimators=200,
            learning_rate=0.05,
            max_depth=3,
            random_state=42,
        ),
    }

    cv = StratifiedKFold(
        n_splits=5,
        shuffle=True,
        random_state=42,
    )

    print("\n--- IMPROVED DATASET ---")
    print("Total projects:", len(data))
    print("Input features:", X.shape[1])

    print("\n--- CROSS-VALIDATION RESULTS ---")

    for name, model in models.items():

        pipeline = Pipeline([
            ("preprocessor", preprocessor),
            ("model", model),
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

        print(f"\nModel: {name}")

        print(
            "Accuracy:",
            round(scores["test_accuracy"].mean(), 4),
        )

        print(
            "F1 Score:",
            round(scores["test_f1"].mean(), 4),
        )

        print(
            "ROC-AUC:",
            round(scores["test_roc_auc"].mean(), 4),
        )


if __name__ == "__main__":
    main()