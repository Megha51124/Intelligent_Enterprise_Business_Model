"""Software project delay prediction experiments. Owner: Liza."""

import json

import numpy as np
import pandas as pd

from catboost import CatBoostClassifier
from lightgbm import LGBMClassifier
from xgboost import XGBClassifier

from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    brier_score_loss,
)
from sklearn.model_selection import (
    StratifiedKFold,
    train_test_split,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from threadpoolctl import threadpool_limits

from app.ml.audit_features import (
    TECH_FEATURES,
    TIMING_CHECK,
    load_data,
)

from app.ml.data_preparation import BASE_DIR


RANDOM_STATE = 42
ARTIFACT_DIR = BASE_DIR / "artifacts"

# Use software-relevant features whose timing is provisionally
# considered suitable for planning-stage experiments.
FEATURES = [
    feature
    for feature in TECH_FEATURES
    if feature not in TIMING_CHECK
]


def engineer_features(data):

    X = data[FEATURES].copy()

    team = X["Team_Size"].clip(lower=1)

    duration = X[
        "Estimated_Timeline_Months"
    ].clip(lower=1)

    budget = X["Project_Budget_USD"]

    complexity = X["Complexity_Score"]

    dependencies = X["External_Dependencies_Count"]

    # Estimated project effort.
    X["Team_Months"] = team * duration

    # Resource and complexity relationships.
    X["Complexity_Per_Member"] = complexity / team

    X["Budget_Per_Member"] = budget / team

    X["Budget_Per_Month"] = budget / duration

    X["Budget_Per_Team_Month"] = (
        budget / X["Team_Months"]
    )

    X["Dependencies_Per_Member"] = dependencies / team

    X["Complexity_Per_Month"] = complexity / duration

    X["Complexity_Per_Team_Month"] = (
        complexity / X["Team_Months"]
    )

    X["Dependency_Complexity"] = (
        dependencies * complexity
    )

    X["Experience_Relative_To_Team_Size"] = (
        X["Past_Similar_Projects"] / team
    )

    return X


def get_feature_types(X):

    numerical = X.select_dtypes(
        include="number"
    ).columns.tolist()

    categorical = [
        column
        for column in X.columns
        if column not in numerical
    ]

    return numerical, categorical


def create_preprocessor(numerical, categorical):

    return ColumnTransformer([
        (
            "numeric",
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


def create_model(name, numerical, categorical):

    if name == "CatBoost":

        # CatBoost receives categorical features directly.
        return CatBoostClassifier(
            iterations=250,
            depth=4,
            learning_rate=0.05,
            l2_leaf_reg=5,
            cat_features=categorical,
            random_seed=RANDOM_STATE,
            verbose=False,
            thread_count=2,
            allow_writing_files=False,
        )

    models = {
        "DummyClassifier": DummyClassifier(
            strategy="most_frequent"
        ),

        "LogisticRegression": LogisticRegression(
            max_iter=2000,
            random_state=RANDOM_STATE,
        ),

        "HistGradientBoosting":
            HistGradientBoostingClassifier(
                max_iter=200,
                learning_rate=0.05,
                max_leaf_nodes=15,
                min_samples_leaf=15,
                l2_regularization=2.0,
                early_stopping=False,
                random_state=RANDOM_STATE,
            ),

        "XGBoost": XGBClassifier(
            n_estimators=250,
            max_depth=3,
            learning_rate=0.05,
            subsample=0.85,
            colsample_bytree=0.85,
            reg_lambda=3.0,
            eval_metric="logloss",
            tree_method="hist",
            random_state=RANDOM_STATE,
            n_jobs=2,
        ),

        "LightGBM": LGBMClassifier(
            n_estimators=250,
            learning_rate=0.05,
            max_depth=4,
            num_leaves=15,
            min_child_samples=25,
            reg_lambda=3.0,
            random_state=RANDOM_STATE,
            verbosity=-1,
            n_jobs=2,
        ),
    }

    return Pipeline([
        (
            "preprocessor",
            create_preprocessor(
                numerical,
                categorical,
            ),
        ),
        ("model", models[name]),
    ])


def prepare_model_input(X, categorical):

    result = X.copy()

    for column in categorical:

        result[column] = (
            result[column]
            .astype("string")
            .fillna("__MISSING__")
            .astype(object)
        )

    return result


def calculate_metrics(y, probability):

    prediction = (
        probability >= 0.5
    ).astype(int)

    return {
        "accuracy": float(
            accuracy_score(y, prediction)
        ),

        "balanced_accuracy": float(
            balanced_accuracy_score(y, prediction)
        ),

        "precision": float(
            precision_score(
                y,
                prediction,
                zero_division=0,
            )
        ),

        "recall": float(
            recall_score(
                y,
                prediction,
                zero_division=0,
            )
        ),

        "f1": float(
            f1_score(
                y,
                prediction,
                zero_division=0,
            )
        ),

        "roc_auc": float(
            roc_auc_score(y, probability)
        ),

        "brier_score": float(
            brier_score_loss(y, probability)
        ),
    }


def main():

    data = load_data()

    development, reserved = train_test_split(
        data,
        test_size=0.20,
        random_state=RANDOM_STATE,
        stratify=data["Delayed"],
    )

    it_data = development[
        development["Project_Type"] == "IT"
    ].reset_index(drop=True)

    other_data = development[
        development["Project_Type"] != "IT"
    ].reset_index(drop=True)

    X_it = engineer_features(it_data)
    y_it = it_data["Delayed"]

    X_other = engineer_features(other_data)
    y_other = other_data["Delayed"]

    numerical, categorical = get_feature_types(X_it)

    X_it = prepare_model_input(
        X_it,
        categorical,
    )

    X_other = prepare_model_input(
        X_other,
        categorical,
    )

    print("\n--- SOFTWARE DATASET ---")

    print("IT development projects:", len(X_it))

    print("Additional projects:", len(X_other))

    print("Base features:", len(FEATURES))

    print("Engineered features:", X_it.shape[1])

    print(
        "Reserved IT projects:",
        (reserved["Project_Type"] == "IT").sum(),
    )

    print("\n--- MODEL FEATURES ---")

    for feature in X_it.columns:
        print(feature)

    cv = StratifiedKFold(
        n_splits=5,
        shuffle=True,
        random_state=RANDOM_STATE,
    )

    # Reuse identical validation folds for every experiment.
    folds = list(cv.split(X_it, y_it))

    model_names = [
        "DummyClassifier",
        "LogisticRegression",
        "HistGradientBoosting",
        "XGBoost",
        "CatBoost",
        "LightGBM",
    ]

    results = []

    for strategy in [
        "IT_ONLY",
        "CROSS_DOMAIN",
    ]:

        print(f"\n--- TRAINING STRATEGY: {strategy} ---")

        for name in model_names:

            fold_results = []

            print(f"\nModel: {name}", flush=True)

            for fold_number, (
                train_index,
                validation_index,
            ) in enumerate(folds, start=1):

                X_train = X_it.iloc[
                    train_index
                ].copy()

                y_train = y_it.iloc[
                    train_index
                ].copy()

                X_validation = X_it.iloc[
                    validation_index
                ]

                y_validation = y_it.iloc[
                    validation_index
                ]

                if strategy == "CROSS_DOMAIN":

                    X_train = pd.concat(
                        [X_train, X_other],
                        ignore_index=True,
                    )

                    y_train = pd.concat(
                        [y_train, y_other],
                        ignore_index=True,
                    )

                model = create_model(
                    name,
                    numerical,
                    categorical,
                )

                with threadpool_limits(limits=2):

                    model.fit(X_train, y_train)

                    probability = model.predict_proba(
                        X_validation
                    )[:, 1]

                metrics = calculate_metrics(
                    y_validation,
                    probability,
                )

                fold_results.append(metrics)

                print(
                    f"Fold {fold_number}: "
                    f"Accuracy={metrics['accuracy']:.4f}, "
                    f"AUC={metrics['roc_auc']:.4f}",
                    flush=True,
                )

            average = {
                metric: float(
                    np.mean([
                        fold[metric]
                        for fold in fold_results
                    ])
                )
                for metric in fold_results[0]
            }

            average["roc_auc_std"] = float(
                np.std([
                    fold["roc_auc"]
                    for fold in fold_results
                ])
            )

            results.append({
                "strategy": strategy,
                "model": name,
                **average,
            })

    report = pd.DataFrame(results).sort_values(
        "roc_auc",
        ascending=False,
    )

    print("\n--- FINAL MODEL COMPARISON ---")

    print(
        report.round(4).to_string(index=False)
    )

    best = report.iloc[0]

    print("\n--- BEST DEVELOPMENT EXPERIMENT ---")

    print("Strategy:", best["strategy"])

    print("Model:", best["model"])

    print("Accuracy:", round(best["accuracy"], 4))

    print("ROC-AUC:", round(best["roc_auc"], 4))

    print("F1 Score:", round(best["f1"], 4))

    ARTIFACT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = (
        ARTIFACT_DIR
        / "software_v3_cv_results.json"
    )

    with open(
        output_path,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            {
                "base_features": FEATURES,
                "model_features": X_it.columns.tolist(),
                "results": report.to_dict(
                    orient="records"
                ),
                "limitations": [
                    "Synthetic project dataset.",
                    "Exploratory development evaluation.",
                    "Reserved records previously evaluated.",
                    "Real-world accuracy not established.",
                    "Feature availability requires confirmation.",
                ],
            },
            file,
            indent=4,
        )

    print("\nResults saved to:", output_path)


if __name__ == "__main__":
    main()