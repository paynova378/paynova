
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Withdrawal,
    MerchantBankAccount,
    BalanceTransaction
)
from app.auth import get_current_merchant

router = APIRouter(
    prefix="/withdrawals",
    tags=["Merchant Withdrawals"]
)


class WithdrawalCreate(BaseModel):
    bank_account_id: str
    amount_paise: int = Field(gt=0, le=100000000)


@router.post("/", status_code=201)
def create_withdrawal(
    data: WithdrawalCreate,
    db: Session = Depends(get_db),
    merchant=Depends(get_current_merchant)
):
    # Check bank account ownership
    account = db.query(MerchantBankAccount).filter(
        MerchantBankAccount.id == data.bank_account_id,
        MerchantBankAccount.merchant_id == merchant.id
    ).first()

    if not account:
        raise HTTPException(
            status_code=404,
            detail="Bank account not found"
        )

    # Only verified accounts can receive sandbox requests
    if account.verification_status != "verified":
        raise HTTPException(
            status_code=409,
            detail="Bank account is not verified."
        )

    # Get merchant balance transactions
    transactions = db.query(BalanceTransaction).filter(
        BalanceTransaction.merchant_id == merchant.id
    ).all()

    balance_paise = sum(
        transaction.amount_paise
        if transaction.transaction_type == "credit"
        else -transaction.amount_paise
        if transaction.transaction_type == "debit"
        else 0
        for transaction in transactions
    )

    # Reserve amounts from earlier sandbox requests
    previous_requests = db.query(Withdrawal).filter(
        Withdrawal.merchant_id == merchant.id,
        Withdrawal.status == "demo_not_processed"
    ).all()

    reserved_paise = sum(
        item.amount_paise for item in previous_requests
    )

    available_paise = balance_paise - reserved_paise

    if data.amount_paise > available_paise:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Insufficient available demo balance.",
                "balance_paise": balance_paise,
                "reserved_paise": reserved_paise,
                "available_paise": available_paise
            }
        )

    # Create sandbox withdrawal request
    withdrawal = Withdrawal(
        merchant_id=merchant.id,
        bank_account_id=account.id,
        amount_paise=data.amount_paise,
        status="demo_not_processed",
        source="demo"
    )

    try:
        db.add(withdrawal)
        db.commit()
        db.refresh(withdrawal)

    except Exception:
        db.rollback()
        raise

    return {
        "withdrawal_id": withdrawal.id,
        "amount_paise": withdrawal.amount_paise,
        "amount_rupees": withdrawal.amount_paise / 100,
        "status": withdrawal.status,
        "mode": "demo",
        "real_money_transferred": False,
        "message": "Sandbox withdrawal request created. No money was transferred."
    }


@router.get("/")
def get_withdrawals(
    db: Session = Depends(get_db),
    merchant=Depends(get_current_merchant)
):
    withdrawals = db.query(Withdrawal).filter(
        Withdrawal.merchant_id == merchant.id
    ).order_by(
        Withdrawal.created_at.desc()
    ).all()

    return {
        "mode": "demo",
        "withdrawals_enabled": False,
        "sandbox_requests_enabled": True,
        "withdrawals": [
            {
                "withdrawal_id": item.id,
                "bank_account_id": item.bank_account_id,
                "amount_paise": item.amount_paise,
                "amount_rupees": item.amount_paise / 100,
                "status": item.status,
                "created_at": item.created_at.isoformat()
            }
            for item in withdrawals
        ]
    }
  
