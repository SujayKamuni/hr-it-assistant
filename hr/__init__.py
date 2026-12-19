"""Employee self-service contracts shared by the MCP server and its client."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class LeaveBalance(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    remaining_days: int = Field(ge=0)
    as_of: date
