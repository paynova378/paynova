
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Withdrawal, MerchantBankAccount
from app.auth import get_current_merchant

router = APIRouter(
    prefix="/withdrawals",
    tags=["Merchant Withdrawals"]
)


class WithdrawalCreate(BaseModel):
    bank_account_id: str
    amount_paise: int = Field(gt=0, le=100000000)


@router.post("/")
def create_withdrawal(
    data: WithdrawalCreate,
    db: Session = Depends(get_db),
    merchant=Depends(get_current_merchant)
):
    account = db.query(MerchantBankAccount).filter(
        MerchantBankAccount.id == data.bank_account_id,
        MerchantBankAccount.merchant_id == merchant.id
    ).first()

    if not account:
        raise HTTPException(
            status_code=404,
            detail="Bank account not found"
        )

    # PayNova is currently in demo mode.
    # No money is transferred or deducted.
    raise HTTPException(
        status_code=403,
        detail={
            "message": "Withdrawals are disabled in demo mode",
            "mode": "demo",
            "withdrawals_enabled": False
        }
    )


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
  
