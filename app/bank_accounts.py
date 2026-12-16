
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.database import get_db
from app.models import Merchant, MerchantBankAccount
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

    @field_validator("bank_name", "account_holder_name")
    @classmethod
    def clean_text(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("This field cannot be empty")

        return value

    @field_validator("ifsc_code", mode="before")
    @classmethod
    def normalize_ifsc(cls, value):
        if not isinstance(value, str):
            raise ValueError("Invalid IFSC code")

        value = value.strip().upper()

        if not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", value):
            raise ValueError("Invalid IFSC code")

        return value


def serialize_bank_account(account):
    return {
        "account_id": account.id,
        "bank_name": account.bank_name,
        "account_holder_name": account.account_holder_name,
        "account_last4": account.account_last4,
        "ifsc_code": account.ifsc_code,
        "verification_status": account.verification_status,
        "is_primary": account.is_primary,
        "created_at": (
            account.created_at.isoformat()
            if account.created_at else None
        )
    }


@router.post("/", status_code=201)
def add_bank_account(
    data: BankAccountCreate,
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):
    try:
        # Lock the merchant row to serialize account creation.
        locked_merchant = (
            db.query(Merchant)
            .filter(Merchant.id == merchant.id)
            .with_for_update()
            .first()
        )

        if not locked_merchant:
            raise HTTPException(
                status_code=404,
                detail="Merchant account not found"
            )

        account = MerchantBankAccount(
            merchant_id=merchant.id,
            bank_name=data.bank_name,
            account_holder_name=data.account_holder_name,
            account_last4=data.account_last4,
            ifsc_code=data.ifsc_code,
            verification_status="pending",
            is_primary=False
        )

        db.add(account)
        db.commit()
        db.refresh(account)

        return {
            "message": "Bank account submitted for verification",
            **serialize_bank_account(account),
            "mode": "production_ready",
            "payout_eligible": False,
            "note": (
                "The account must be verified through an authorised "
                "verification process before it can receive payouts."
            )
        }

    except HTTPException:
        db.rollback()
        raise

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to save bank account"
        )


@router.get("/")
def get_bank_accounts(
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):
    accounts = (
        db.query(MerchantBankAccount)
        .filter(
            MerchantBankAccount.merchant_id == merchant.id
        )
        .order_by(MerchantBankAccount.created_at.desc())
        .all()
    )

    return {
        "merchant_id": merchant.id,
        "accounts": [
            serialize_bank_account(account)
            for account in accounts
        ]
    }


@router.put("/{account_id}/primary")
def set_primary_bank_account(
    account_id: str,
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):
    try:
        locked_merchant = (
            db.query(Merchant)
            .filter(Merchant.id == merchant.id)
            .with_for_update()
            .first()
        )

        if not locked_merchant:
            raise HTTPException(
                status_code=404,
                detail="Merchant account not found"
            )

        account = (
            db.query(MerchantBankAccount)
            .filter(
                MerchantBankAccount.id == account_id,
                MerchantBankAccount.merchant_id == merchant.id
            )
            .first()
        )

        if not account:
            raise HTTPException(
                status_code=404,
                detail="Bank account not found"
            )

        if account.verification_status != "verified":
            raise HTTPException(
                status_code=409,
                detail="Only verified bank accounts can be primary"
            )

        db.query(MerchantBankAccount).filter(
            MerchantBankAccount.merchant_id == merchant.id,
            MerchantBankAccount.is_primary.is_(True)
        ).update(
            {"is_primary": False},
            synchronize_session=False
        )

        account.is_primary = True

        db.commit()
        db.refresh(account)

        return {
            "message": "Primary bank account updated",
            **serialize_bank_account(account)
        }

    except HTTPException:
        db.rollback()
        raise

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to update primary bank account"
        )
      
