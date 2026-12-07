
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import MerchantBankAccount
from app.auth import get_current_merchant

router = APIRouter(
    prefix="/bank-accounts",
    tags=["Merchant Bank Accounts"]
)


class BankAccountCreate(BaseModel):
    bank_name: str = Field(min_length=2, max_length=100)
    account_holder_name: str = Field(min_length=2, max_length=150)
    account_last4: str = Field(pattern=r"^[0-9]{4}$")
    ifsc_code: str = Field(min_length=11, max_length=11)

    @field_validator("ifsc_code")
    @classmethod
    def validate_ifsc(cls, value):
        value = value.strip().upper()

        if not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", value):
            raise ValueError("Invalid IFSC format")

        return value


@router.post("/")
def add_bank_account(
    data: BankAccountCreate,
    db: Session = Depends(get_db),
    merchant=Depends(get_current_merchant)
):
    existing = db.query(MerchantBankAccount).filter(
        MerchantBankAccount.merchant_id == merchant.id
    ).first()

    account = MerchantBankAccount(
        merchant_id=merchant.id,
        bank_name=data.bank_name.strip(),
        account_holder_name=data.account_holder_name.strip(),
        account_last4=data.account_last4,
        ifsc_code=data.ifsc_code,
        verification_status="pending",
        is_primary=existing is None
    )

    db.add(account)
    db.commit()
    db.refresh(account)

    return {
        "message": "Demo bank account added successfully",
        "account_id": account.id,
        "bank_name": account.bank_name,
        "account_holder_name": account.account_holder_name,
        "account_last4": account.account_last4,
        "ifsc_code": account.ifsc_code,
        "verification_status": account.verification_status,
        "is_primary": account.is_primary,
        "mode": "demo"
    }


@router.get("/")
def get_bank_accounts(
    db: Session = Depends(get_db),
    merchant=Depends(get_current_merchant)
):
    accounts = db.query(MerchantBankAccount).filter(
        MerchantBankAccount.merchant_id == merchant.id
    ).all()

    return {
        "mode": "demo",
        "accounts": [
            {
                "account_id": account.id,
                "bank_name": account.bank_name,
                "account_holder_name": account.account_holder_name,
                "account_last4": account.account_last4,
                "ifsc_code": account.ifsc_code,
                "verification_status": account.verification_status,
                "is_primary": account.is_primary
            }
            for account in accounts
        ]
    }
  
