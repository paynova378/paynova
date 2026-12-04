
from pydantic import BaseModel, Field, ConfigDict
from typing import Literal


class MerchantRegister(BaseModel):
    business_name: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=12, max_length=72)


class MerchantLogin(BaseModel):
    email: str
    password: str


class MerchantResponse(BaseModel):
    id: str
    business_name: str
    email: str

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class PaymentCreate(BaseModel):
    amount_paise: int = Field(gt=0, le=100000000)
    currency: Literal["INR"] = "INR"
