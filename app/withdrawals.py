
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.database import get_db
from app.auth import get_current_merchant
from app.models import (
    Merchant,
    MerchantBankAccount,
    Withdrawal,
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
)

router = APIRouter(
    prefix="/withdrawals",
    tags=["Merchant Withdrawals"]
)


class WithdrawalCreate(BaseModel):
    bank_account_id: str
    amount_paise: int = Field(gt=0, le=100000000)


def get_merchant_ledger_balance(db, merchant):
    """Calculate the merchant's posted liability balance."""

    accounts = (
        db.query(LedgerAccount)
        .filter(
            LedgerAccount.owner_type == "merchant",
            LedgerAccount.owner_id == merchant.id,
            LedgerAccount.account_type == "liability",
            LedgerAccount.currency == merchant.account_currency,
            LedgerAccount.status == "active"
        )
        .all()
    )

    account_ids = [account.id for account in accounts]

    if not account_ids:
        return 0

    entries = (
        db.query(LedgerEntry)
        .join(
            LedgerTransaction,
            LedgerEntry.transaction_id == LedgerTransaction.id
        )
        .filter(
            LedgerEntry.ledger_account_id.in_(account_ids),
            LedgerTransaction.status == "posted",
            LedgerTransaction.currency == merchant.account_currency
        )
        .all()
    )

    balance = 0

    for entry in entries:
        if entry.entry_type == "credit":
            balance += entry.amount_paise
        elif entry.entry_type == "debit":
            balance -= entry.amount_paise

    return balance


def get_reserved_amount(db, merchant_id):
    """Count funds reserved by outstanding withdrawal requests."""

    reservations = (
        db.query(Withdrawal)
        .filter(
            Withdrawal.merchant_id == merchant_id,
            Withdrawal.status.in_([
                "pending",
                "processing",
                "demo_not_processed"
            ])
        )
        .all()
    )

    return sum(item.amount_paise for item in reservations)


@router.post("/", status_code=201)
def create_withdrawal(
    data: WithdrawalCreate,
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):
    try:
        # Lock merchant row to serialize withdrawal requests.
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

        # Require an active merchant account.
        if (
            locked_merchant.account_status != "active"
            or not locked_merchant.is_account_active
        ):
            raise HTTPException(
                status_code=403,
                detail="Merchant account is not active."
            )

        if locked_merchant.verification_status != "verified":
            raise HTTPException(
                status_code=403,
                detail="Merchant verification is required."
            )

        # Verify bank account ownership.
        account = (
            db.query(MerchantBankAccount)
            .filter(
                MerchantBankAccount.id == data.bank_account_id,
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
                detail="Bank account is not verified."
            )

        # Calculate posted ledger balance.
        balance_paise = get_merchant_ledger_balance(
            db,
            locked_merchant
        )

        # Account for outstanding withdrawal reservations.
        reserved_paise = get_reserved_amount(
            db,
            merchant.id
        )

        available_paise = balance_paise - reserved_paise

        if data.amount_paise > available_paise:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "Insufficient available balance.",
                    "balance_paise": balance_paise,
                    "reserved_paise": reserved_paise,
                    "available_paise": available_paise
                }
            )

        # Create an internal withdrawal request.
        # No actual money is transferred here.
        withdrawal = Withdrawal(
            merchant_id=merchant.id,
            bank_account_id=account.id,
            amount_paise=data.amount_paise,
            status="pending",
            source="internal"
        )

        db.add(withdrawal)
        db.commit()
        db.refresh(withdrawal)

        return {
            "withdrawal_id": withdrawal.id,
            "amount_paise": withdrawal.amount_paise,
            "amount_rupees": withdrawal.amount_paise / 100,
            "currency": locked_merchant.account_currency,
            "status": withdrawal.status,
            "mode": "production_ready",
            "funds_reserved": True,
            "real_money_transferred": False,
            "payout_enabled": False,
            "message": (
                "Withdrawal request recorded. Actual payout processing "
                "requires an authorised payout provider."
            )
        }

    except HTTPException:
        db.rollback()
        raise

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to create withdrawal request."
        )


@router.get("/")
def get_withdrawals(
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):
    withdrawals = (
        db.query(Withdrawal)
        .filter(Withdrawal.merchant_id == merchant.id)
        .order_by(Withdrawal.created_at.desc())
        .all()
    )

    return {
        "merchant_id": merchant.id,
        "currency": merchant.account_currency,
        "payout_enabled": False,
        "withdrawals": [
            {
                "withdrawal_id": item.id,
                "bank_account_id": item.bank_account_id,
                "amount_paise": item.amount_paise,
                "amount_rupees": item.amount_paise / 100,
                "status": item.status,
                "source": item.source,
                "created_at": (
                    item.created_at.isoformat()
                    if item.created_at else None
                )
            }
            for item in withdrawals
        ]
      }
  
