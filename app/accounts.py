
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
        "account_reference": merchant.account_reference,

        "business_name": merchant.business_name,
        "full_name": merchant.full_name,
        "email": merchant.email,
        "phone": merchant.phone,

        "account_status": merchant.account_status,
        "verification_status": merchant.verification_status,
        "account_active": merchant.is_account_active,

        "currency": merchant.account_currency,

        "business_details": {
            "business_type": merchant.business_type,
            "business_category": merchant.business_category,
            "country": merchant.country,
            "state": merchant.state,
            "city": merchant.city,
            "business_address": merchant.business_address,
            "website": merchant.website
        },

        "environment": "sandbox",

        "payment_processing_enabled": False,
        "real_money_enabled": False,

        "created_at": merchant.created_at,
        "updated_at": merchant.updated_at,

        "message": (
            "Merchant account retrieved successfully. "
            "Live payment processing remains disabled "
            "until provider authorisation, verification "
            "and production configuration are complete."
        )
    }
  
