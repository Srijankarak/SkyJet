from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StartPayment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    booking_id: UUID


class VerifyPayment(StartPayment):
    razorpay_order_id: str = Field(pattern=r"^order_[a-zA-Z0-9]{1,64}$")
    razorpay_payment_id: str = Field(pattern=r"^pay_[a-zA-Z0-9]{1,64}$")
    razorpay_signature: str = Field(pattern=r"^[0-9a-f]{64}$")
