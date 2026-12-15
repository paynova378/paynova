
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_merchant
from app.models import Merchant

router = APIRouter(
    prefix="/accounts",
    tags=["Account Engine"]
)


@router.get("/me")
def get_my_account(
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):
    return {
        "merchant_id": merchant.id,
        "business_name": merchant.business_name,
        "account_status": "active",
        "currency": "INR",
        "mode": "sandbox",
        "environment": "sandbox",
        "payment_processing_enabled": False,
        "real_money_enabled": False,
        "message": (
            "Merchant account is active in sandbox mode. "
            "Live payment processing requires separate "
            "authorisation and configuration."
        )
    }
  
