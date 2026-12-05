
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Payment, Merchant
from app.schemas import PaymentCreate
from app.api_key_auth import get_current_merchant_from_api_key

router = APIRouter(prefix="/payments", tags=["Payments"])


@router.post("/create")
def create_payment(
    data: PaymentCreate,
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(
        get_current_merchant_from_api_key
    )
):
    payment = Payment(
        merchant_id=merchant.id,
        amount_paise=data.amount_paise,
        currency=data.currency,
        status="created"
    )

    db.add(payment)
    db.commit()
    db.refresh(payment)

    return {
        "payment_id": payment.id,
        "amount_paise": payment.amount_paise,
        "currency": payment.currency,
        "status": payment.status
    }


@router.get("/{payment_id}")
def get_payment(
    payment_id: str,
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(
        get_current_merchant_from_api_key
    )
):
    payment = db.query(Payment).filter(
        Payment.id == payment_id,
        Payment.merchant_id == merchant.id
    ).first()

    if not payment:
        raise HTTPException(
            status_code=404,
            detail="Payment not found"
        )

    return {
        "payment_id": payment.id,
        "amount_paise": payment.amount_paise,
        "currency": payment.currency,
        "status": payment.status
    }
    
