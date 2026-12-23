"""ML request and response schemas. Owner: Liza."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from datetime import datetime


class PredictionRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    Project_Type: Literal[
        "IT",
        "Construction",
        "R&D",
        "Manufacturing",
        "Marketing",
        "Healthcare",
    ]

    Team_Size: int = Field(ge=2, le=50)

    Estimated_Timeline_Months: int = Field(
        ge=2, le=36
    )

    Complexity_Score: float = Field(
        ge=1.62, le=10
    )

    Methodology_Used: Literal[
        "Waterfall",
        "Kanban",
        "Agile",
        "Scrum",
        "Hybrid",
    ]

    Team_Experience_Level: Literal[
        "Senior",
        "Mixed",
        "Junior",
        "Expert",
    ]

    External_Dependencies_Count: int = Field(
        ge=0, le=7
    )

    Requirement_Stability: Literal[
        "Moderate",
        "Stable",
        "Volatile",
    ]

    Priority_Level: Literal[
        "Medium",
        "Low",
        "High",
        "Critical",
    ]

    Project_Budget_USD: float = Field(
        ge=159355.55,
        le=3768354.37,
    )


class RiskFactor(BaseModel):

    feature: str

    contribution: float

    direction: Literal[
        "increases_delay_score",
        "decreases_delay_score",
    ]


class PredictionResponse(BaseModel):

    prediction: Literal["delayed", "on_time"]

    delay_probability: float = Field(ge=0, le=1)

    delay_risk_percentage: float = Field(
        ge=0, le=100
    )

    model_name: str

    model_version: str

    risk_factors: list[RiskFactor]

    limitation: str


class ProjectPredictionResponse(PredictionResponse):

    project_id: UUID


class RiskProfileResponse(PredictionRequest):

    project_id: UUID
    organization_id: UUID
    created_at: datetime
    updated_at: datetime