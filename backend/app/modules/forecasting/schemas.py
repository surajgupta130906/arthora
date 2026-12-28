from pydantic import BaseModel, Field, model_validator


class DelayScenarioRequest(BaseModel):

    payment_id: int = Field(gt=0)

    delay_days: int = Field(
        ge=0,
        le=90
    )


class PaymentDelay(BaseModel):

    payment_id: int = Field(
        gt=0,
        strict=True
    )

    delay_days: int = Field(
        ge=0,
        le=90,
        strict=True
    )


class MultipleDelayScenarioRequest(BaseModel):

    locked_bill_ids: list[int] = Field(default_factory=list, max_length=1000)
    max_extension_days: int = Field(default=7, ge=0, le=30, strict=True)
    delays: list[PaymentDelay] = Field(
        min_length=1,
        max_length=100
    )

    @model_validator(mode="after")
    def validate_unique_payments(self):

        payment_ids = [
            item.payment_id
            for item in self.delays
        ]

        if len(payment_ids) != len(set(payment_ids)):

            raise ValueError(
                "Duplicate payment IDs are not allowed"
            )

        return self
