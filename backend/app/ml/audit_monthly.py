"""Monthly dataset and leakage audit. Owner: Liza."""

import numpy as np

from app.ml.data_preparation import load_datasets


def main():

    _, _, monthly = load_datasets()

    monthly = monthly.sort_values(
        ["Project_ID", "Month"]
    )

    final_rows = (
        monthly.groupby("Project_ID")
        .tail(1)
    )

    print("\n--- CUMULATIVE VALUE AUDIT ---")

    print(
        "Final PV equals planned budget:",
        np.isclose(
            final_rows["PV"],
            final_rows["Planned_Budget"],
        ).sum(),
    )

    print(
        "Final AC equals actual total cost:",
        np.isclose(
            final_rows["AC"],
            final_rows["Actual_Cost"],
        ).sum(),
    )

    delayed = monthly.loc[
        (
            monthly["Actual_Duration_Months"]
            > monthly["Estimated_Timeline_Months"]
        )
        &
        (
            monthly["Month"]
            == monthly["Estimated_Timeline_Months"]
        )
    ]

    print("\n--- SCHEDULE LEAKAGE AUDIT ---")

    print("Delayed projects:", len(delayed))

    print(
        "PV below budget at planned deadline:",
        (
            delayed["PV"]
            < delayed["Planned_Budget"] - 0.000001
        ).sum(),
    )

    print("\n--- CONCLUSION ---")

    print(
        "PV, EV and AC behave as cumulative project values."
    )

    print(
        "Do not apply cumulative sums to them again."
    )

    print(
        "Simulated monthly features may depend on "
        "future project outcomes."
    )


if __name__ == "__main__":
    main()