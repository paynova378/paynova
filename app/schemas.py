
from pydantic import (
    BaseModel,
    Field,
    ConfigDict,
    model_validator
)
from typing import Literal, Optional
from datetime import datetime


# ==================================
# MERCHANT AUTHENTICATION
# ==================================

class MerchantRegister(BaseModel):

    full_name: str = Field(min_length=2, max_length=150)
    business_name: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=5, max_length=255)
    phone: str = Field(min_length=7, max_length=30)

    password: str = Field(min_length=12, max_length=72)

    business_type: Literal[
        "Individual Seller",
        "Sole Proprietorship",
        "Partnership",
        "Private Limited Company",
        "Public Limited Company",
        "Other"
    ]

    other_business_type: Optional[str] = Field(
        default=None,
        max_length=150
    )

    business_category: str = Field(min_length=2, max_length=150)

    business_description: Optional[str] = Field(
        default=None,
        max_length=1000
    )

    operating_mode: Literal["Online", "Offline", "Both"]

    country: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    city: str = Field(min_length=2, max_length=100)

    business_address: Optional[str] = Field(
        default=None,
        max_length=255
    )

    website: Optional[str] = Field(
        default=None,
        max_length=255
    )

    expected_monthly_volume: Optional[str] = Field(
        default=None,
        max_length=100
    )

    @model_validator(mode="after")
    def validate_business_type(self):

        if self.business_type == "Other":
            if not self.other_business_type or not self.other_business_type.strip():
                raise ValueError(
                    "Please describe your business type"
                )

        return self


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


# ==================================
# PAYMENT
# ==================================

class PaymentCreate(BaseModel):
    amount_paise: int = Field(gt=0, le=100000000)
    currency: Literal["INR"] = "INR"


# ==================================
# SUBSCRIPTION
# ==================================

class SubscriptionCreate(BaseModel):
    plan_name: Literal["starter", "growth", "business"]


class SubscriptionResponse(BaseModel):
    id: str
    merchant_id: str
    plan_name: str
    status: str
    started_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ==================================
# BILLING RECORD
# ==================================

class BillingRecordResponse(BaseModel):
    id: str
    merchant_id: str
    amount_paise: int
    billing_type: str
    status: str
    description: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
  
