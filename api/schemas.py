from pydantic import BaseModel, ConfigDict, Field


class Txn(BaseModel):
    # extra="forbid" rejects unexpected fields such as a PIN or OTP
    model_config = ConfigDict(extra="forbid")

    txn_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    user_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    amount: float = Field(gt=0, le=1_000_000)
    user_avg_amount: float = Field(gt=0, le=1_000_000)
    hour: int = Field(ge=0, le=23)
    new_device: bool
    new_payee: bool
    txns_last_hour: int = Field(ge=0, le=1000)


class Label(BaseModel):
    confirmed_fraud: bool
