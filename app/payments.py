
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Payment, PaymentSession, Merchant
from app.schemas import PaymentCreate
from app.api_key_auth import get_current_merchant_from_api_key
from app.qr_generator import generate_qr

router = APIRouter(prefix="/payments", tags=["Payments"])


# ---------------------------------
# CREATE PAYMENT
# ---------------------------------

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


# ---------------------------------
# CREATE CHECKOUT SESSION
# ---------------------------------

@router.post("/sessions")
def create_payment_session(
    data: PaymentCreate,
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(
        get_current_merchant_from_api_key
    )
):
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=5)

    session = PaymentSession(
        merchant_id=merchant.id,
        amount_paise=data.amount_paise,
        currency=data.currency,
        status="created",
        created_at=now,
        expires_at=expires_at
    )

    db.add(session)
    db.commit()
    db.refresh(session)

    return {
        "session_id": session.id,
        "amount_paise": session.amount_paise,
        "currency": session.currency,
        "status": session.status,
        "expires_at": session.expires_at.isoformat(),
        "checkout_path": (
            f"/checkout.html?session_id={session.id}"
        )
    }


# ---------------------------------
# PUBLIC CHECKOUT SESSION
# ---------------------------------

@router.get("/sessions/{session_id}")
def get_payment_session(
    session_id: str,
    db: Session = Depends(get_db)
):
    session = db.query(PaymentSession).filter(
        PaymentSession.id == session_id
    ).first()

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Checkout session not found"
        )

    now = datetime.now(timezone.utc)
    expires_at = session.expires_at

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if session.status == "created" and now >= expires_at:
        session.status = "expired"
        db.commit()
        db.refresh(session)

    return {
        "session_id": session.id,
        "business_name": session.merchant.business_name,
        "amount_paise": session.amount_paise,
        "currency": session.currency,
        "status": session.status,
        "expires_at": session.expires_at.isoformat()
    }


# ---------------------------------
# SESSION-SPECIFIC DEMO QR
# ---------------------------------

@router.get("/qr-demo/{session_id}")
def generate_demo_qr(
    session_id: str,
    db: Session = Depends(get_db)
):
    session = db.query(PaymentSession).filter(
        PaymentSession.id == session_id
    ).first()

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Checkout session not found"
        )

    now = datetime.now(timezone.utc)
    expires_at = session.expires_at

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if session.status == "created" and now >= expires_at:
        session.status = "expired"
        db.commit()
        db.refresh(session)

    if session.status != "created":
        raise HTTPException(
            status_code=410,
            detail="Checkout session is no longer active"
        )

    demo_data = (
        "PAYNOVA DEMO ONLY - NOT A REAL PAYMENT\n"
        f"SESSION: {session.id}\n"
        f"AMOUNT: {session.amount_paise} PAISE\n"
        f"CURRENCY: {session.currency}\n"
        f"EXPIRES: {session.expires_at.isoformat()}"
    )

    qr_image = generate_qr(demo_data)

    return {
        "status": "success",
        "type": "demo",
        "session_id": session.id,
        "amount_paise": session.amount_paise,
        "qr_image": qr_image,
        "message": "Session-specific demo QR generated"
    }


# ---------------------------------
# GET PAYMENT
# ---------------------------------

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
  
