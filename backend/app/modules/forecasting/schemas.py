from pydantic import BaseModel, Field


class DelayScenarioRequest(BaseModel):

    payment_id: int = Field(gt=0)

    delay_days: int = Field(
        ge=0,
        le=90
    )