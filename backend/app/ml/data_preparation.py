"""Dataset loading and preparation. Owner: Liza."""

from pathlib import Path
from io import StringIO

import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[2]

RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"


# Candidate features available before a project's outcome.
FEATURES = [
    "Project_Type",
    "Team_Size",
    "Estimated_Timeline_Months",
    "Complexity_Score",
    "Methodology_Used",
    "Team_Experience_Level",
    "External_Dependencies_Count",
    "Requirement_Stability",
    "Priority_Level",
    "Project_Budget_USD",
]


def load_excel_dataset(path):

    data = pd.read_excel(
        path,
        keep_default_na=False,
    )

    # These Excel files contain CSV records inside one column.
    if len(data.columns) == 1:

        csv_text = (
            str(data.columns[0])
            + "\n"
            + "\n".join(data.iloc[:, 0].astype(str))
        )

        data = pd.read_csv(
            StringIO(csv_text),
            keep_default_na=False,
            na_values=[""],
        )

    return data


def load_datasets():

    raw_data = pd.read_csv(
        RAW_DIR / "project_risk_raw_dataset.csv",
        keep_default_na=False,
        na_values=[""],
    )

    summary_data = load_excel_dataset(
        RAW_DIR / "project_delay_cost_overrun_summary_final.csv.xlsx"
    )

    monthly_data = load_excel_dataset(
        RAW_DIR / "simulated_project_ev_metrics_final.csv.xlsx"
    )

    return raw_data, summary_data, monthly_data


def validate_datasets(raw_data, summary_data, monthly_data):

    if raw_data["Project_ID"].duplicated().any():
        raise ValueError("Duplicate project IDs in raw data")

    if summary_data["Project_ID"].duplicated().any():
        raise ValueError("Duplicate project IDs in summary data")

    if monthly_data.duplicated(["Project_ID", "Month"]).any():
        raise ValueError("Duplicate monthly project records")

    raw_ids = set(raw_data["Project_ID"])
    summary_ids = set(summary_data["Project_ID"])
    monthly_ids = set(monthly_data["Project_ID"])

    if not raw_ids == summary_ids == monthly_ids:
        raise ValueError("Project IDs do not match across datasets")

    calculated_delay = (
        summary_data["Actual_Duration_Months"]
        - summary_data["Estimated_Timeline_Months"]
    )

    if not calculated_delay.eq(summary_data["Schedule_Delay"]).all():
        raise ValueError("Inconsistent schedule delay values")

    print("\nDataset validation successful")


def prepare_dataset(raw_data, summary_data):

    merged_data = raw_data.merge(
        summary_data[["Project_ID", "Schedule_Delay"]],
        on="Project_ID",
        how="inner",
        validate="one_to_one",
    )

    # Create our binary classification target.
    merged_data["Delayed"] = (
        merged_data["Schedule_Delay"] > 0
    ).astype(int)

    # Explicit feature selection prevents outcome columns
    # from accidentally becoming model inputs.
    training_data = merged_data[
        ["Project_ID"] + FEATURES + ["Delayed"]
    ].copy()

    return training_data


def inspect_dataset(data):

    print("\n--- TRAINING DATASET ---")
    print("Shape:", data.shape)

    print("\n--- FIRST FIVE ROWS ---")
    print(data.head().to_string(index=False))

    print("\n--- DATA TYPES ---")
    print(data.dtypes)

    print("\n--- MISSING VALUES ---")
    print(data.isnull().sum())

    print("\n--- DUPLICATE RECORDS ---")
    print(data.duplicated().sum())

    print("\n--- TARGET DISTRIBUTION ---")
    print(data["Delayed"].value_counts())

    print("\n--- TARGET PERCENTAGE ---")
    print(
        data["Delayed"]
        .value_counts(normalize=True)
        .mul(100)
        .round(2)
    )

    print("\n--- NUMERICAL STATISTICS ---")
    print(data[FEATURES].describe())

    print("\n--- PROJECT TYPES ---")
    print(data["Project_Type"].value_counts())


def main():

    raw_data, summary_data, monthly_data = load_datasets()

    print("Raw dataset:", raw_data.shape)
    print("Summary dataset:", summary_data.shape)
    print("Monthly dataset:", monthly_data.shape)

    validate_datasets(
        raw_data,
        summary_data,
        monthly_data,
    )

    training_data = prepare_dataset(
        raw_data,
        summary_data,
    )

    inspect_dataset(training_data)

    PROCESSED_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = PROCESSED_DIR / "project_training_data.csv"

    training_data.to_csv(
        output_path,
        index=False,
    )

    print("\nProcessed dataset saved successfully:")
    print(output_path)


if __name__ == "__main__":
    main()