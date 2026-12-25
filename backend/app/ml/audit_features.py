"""Software project feature audit. Owner: Liza."""

import numpy as np
import pandas as pd

from sklearn.impute import SimpleImputer
from sklearn.model_selection import (
    train_test_split,
    StratifiedKFold,
    cross_val_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.tree import DecisionTreeClassifier

from app.ml.data_preparation import (
    RAW_DIR,
    load_excel_dataset,
)


# Features relevant to IT and software projects.
TECH_FEATURES = [
    "Team_Size",
    "Project_Budget_USD",
    "Estimated_Timeline_Months",
    "Complexity_Score",
    "Stakeholder_Count",
    "Methodology_Used",
    "Team_Experience_Level",
    "Past_Similar_Projects",
    "External_Dependencies_Count",
    "Requirement_Stability",
    "Historical_Risk_Incidents",
    "Technology_Familiarity",
    "Integration_Complexity",
    "Resource_Availability",
    "Priority_Level",
    "Cross_Functional_Dependencies",
    "Previous_Delivery_Success_Rate",
    "Technical_Debt_Level",
    "Project_Manager_Experience",
    "Org_Process_Maturity",
    "Tech_Environment_Stability",
    "Resource_Contention_Level",
    "Change_Control_Maturity",
    "Risk_Management_Maturity",
    "Documentation_Quality",
]


# Confirm these are measured at prediction time.
TIMING_CHECK = {
    "Requirement_Stability",
    "Resource_Availability",
    "Technical_Debt_Level",
    "Tech_Environment_Stability",
    "Resource_Contention_Level",
    "Documentation_Quality",
    "Historical_Risk_Incidents",
}


def load_data():
    raw = pd.read_csv(
        RAW_DIR / "project_risk_raw_dataset.csv",
        keep_default_na=False,
        na_values=[""],
    )

    summary = load_excel_dataset(
        RAW_DIR /
        "project_delay_cost_overrun_summary_final.csv.xlsx"
    )

    if set(raw["Project_ID"]) != set(summary["Project_ID"]):
        raise ValueError("Project IDs do not match.")

    if summary["Schedule_Delay"].isna().any():
        raise ValueError("Missing target values.")

    data = raw.merge(
        summary[["Project_ID", "Schedule_Delay"]],
        on="Project_ID",
        validate="one_to_one",
    )

    data["Delayed"] = (
        data["Schedule_Delay"] > 0
    ).astype(int)

    return data


def evaluate_feature(data, feature):
    X = data[[feature]].copy()
    y = data["Delayed"]

    model = DecisionTreeClassifier(
        max_depth=3,
        min_samples_leaf=20,
        random_state=42,
    )

    if pd.api.types.is_numeric_dtype(X[feature]):
        pipeline = Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("model", model),
        ])

    else:
        X = X.astype(object).where(X.notna(), np.nan)

        pipeline = Pipeline([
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
            ("model", model),
        ])

    cv = StratifiedKFold(
        n_splits=5,
        shuffle=True,
        random_state=42,
    )

    scores = cross_val_score(
        pipeline,
        X,
        y,
        cv=cv,
        scoring="roc_auc",
        error_score="raise",
    )

    return scores.mean()


def main():
    data = load_data()

    missing = set(TECH_FEATURES) - set(data.columns)

    if missing:
        raise ValueError(f"Missing features: {missing}")

    # Preserve the previous development/test split.
    development, reserved = train_test_split(
        data,
        test_size=0.20,
        random_state=42,
        stratify=data["Delayed"],
    )

    it_data = development[
        development["Project_Type"] == "IT"
    ].copy()

    print("\n--- DATASET OVERVIEW ---")
    print("Total projects:", len(data))

    print(
        "Total IT projects:",
        (data["Project_Type"] == "IT").sum(),
    )

    print("Development projects:", len(development))
    print("IT development projects:", len(it_data))

    print(
        "Reserved IT projects:",
        (reserved["Project_Type"] == "IT").sum(),
    )

    print("Selected technical features:", len(TECH_FEATURES))

    print("\n--- IT TARGET DISTRIBUTION ---")
    print(it_data["Delayed"].value_counts())

    results = []

    print("\n--- AUDITING TECHNICAL FEATURES ---")

    for feature in TECH_FEATURES:

        if it_data[feature].nunique() <= 1:
            continue

        it_auc = evaluate_feature(it_data, feature)
        all_auc = evaluate_feature(development, feature)

        results.append({
            "feature": feature,
            "IT_ROC_AUC": round(it_auc, 4),
            "All_ROC_AUC": round(all_auc, 4),
            "missing_IT": int(
                it_data[feature].isna().sum()
            ),
            "timing_check": feature in TIMING_CHECK,
        })

    report = pd.DataFrame(results).sort_values(
        "IT_ROC_AUC",
        ascending=False,
    )

    print("\n--- SOFTWARE FEATURE RANKING ---")
    print(report.to_string(index=False))

    print("\n--- TOP 10 IT FEATURES ---")
    print(report.head(10).to_string(index=False))

    print(
        "\nVendor, funding, seasonal, financial outcome "
        "and monthly performance features excluded."
    )

    print(
        "\nFeature scores are exploratory, not final "
        "model performance."
    )


if __name__ == "__main__":
    main()