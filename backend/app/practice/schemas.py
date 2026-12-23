from pydantic import BaseModel, ConfigDict, Field


class DepartmentCreate(BaseModel):
    """What the client is allowed to send."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=80, examples=["Engineering"])


class DepartmentRead(BaseModel):
    """What the server sends back."""

    id: int
    name: str
