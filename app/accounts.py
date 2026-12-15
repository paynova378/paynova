from fastapi import APIRouter, Depends, HTTPException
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
        "account_status": "sandbox",
        "currency": "INR",
        "mode": "sandbox",
        "real_money_enabled": False
    }
