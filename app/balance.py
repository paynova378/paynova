
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import BalanceTransaction
from app.auth import get_current_merchant

router = APIRouter(prefix="/balance", tags=["Merchant Balance"])


@router.get("/")
def get_balance(
    db: Session = Depends(get_db),
    merchant=Depends(get_current_merchant)
):
    transactions = (
        db.query(BalanceTransaction)
        .filter(
            BalanceTransaction.merchant_id == merchant.id
        )
        .order_by(BalanceTransaction.created_at.desc())
        .all()
    )

    balance_paise = sum(
    transaction.amount_paise
    if transaction.transaction_type == "credit"
    else -transaction.amount_paise
    if transaction.transaction_type == "debit"
    else 0
    for transaction in transactions
    )

    return {
        "business_name": merchant.business_name,
        "currency": "INR",
        "balance_paise": balance_paise,
        "balance_rupees": balance_paise / 100,
        "mode": "demo",
        "withdrawals_enabled": False,
        "transactions": [
            {
                "transaction_id": transaction.id,
                "amount_paise": transaction.amount_paise,
                "amount_rupees": transaction.amount_paise / 100,
                "type": transaction.transaction_type,
                "description": transaction.description,
                "source": transaction.source,
                "created_at": transaction.created_at.isoformat()
            }
            for transaction in transactions
        ]
    }
  
