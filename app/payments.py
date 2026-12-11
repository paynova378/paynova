
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Payment,
    PaymentSession,
    PaymentEvent,
    Merchant
)
from app.schemas import PaymentCreate
from app.api_key_auth import get_current_merchant_from_api_key
from app.qr_generator import generate_qr

router = APIRouter(prefix="/payments", tags=["Payments"])


# =================================
# HELPERS
# =================================

def utc_now():
    return datetime.now(timezone.utc)


def record_event(
    db,
    merchant_id,
    event_type,
    description,
    payment_id=None,
    session_id=None
):
    event = PaymentEvent(
        merchant_id=merchant_id,
        payment_id=payment_id,
        session_id=session_id,
        event_type=event_type,
        description=description,
        source="sandbox"
    )
    db.add(event)


def is_session_expired(session):
    expires_at = session.expires_at

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    return utc_now() >= expires_at


def expire_session_if_needed(db, session):
    if session.status == "created" and is_session_expired(session):

        session.status = "expired"

        payment = session.payment

        if payment and payment.status == "created":
            payment.status = "expired"

        record_event(
            db=db,
            merchant_id=session.merchant_id,
            payment_id=payment.id if payment else None,
            session_id=session.id,
            event_type="checkout_session_expired",
            description="Sandbox checkout session expired."
        )

        db.commit()
        db.refresh(session)

    return session


def get_session_or_404(db, session_id):
    session = db.query(PaymentSession).filter(
        PaymentSession.id == session_id
    ).first()

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Checkout session not found"
        )

    return session


# =================================
# CREATE STANDALONE TEST PAYMENT
# =================================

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

    try:
        db.add(payment)
        db.flush()

        record_event(
            db=db,
            merchant_id=merchant.id,
            payment_id=payment.id,
            event_type="payment_created",
            description="Sandbox payment created."
        )

        db.commit()
        db.refresh(payment)

    except Exception:
        db.rollback()
        raise

    return {
        "payment_id": payment.id,
        "payment_session_id": None,
        "amount_paise": payment.amount_paise,
        "currency": payment.currency,
        "status": payment.status,
        "mode": "sandbox"
    }


# =================================
# CREATE CHECKOUT SESSION
# =================================

@router.post("/sessions")
def create_payment_session(
    data: PaymentCreate,
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(
        get_current_merchant_from_api_key
    )
):
    now = utc_now()

    session = PaymentSession(
        merchant_id=merchant.id,
        amount_paise=data.amount_paise,
        currency=data.currency,
        status="created",
        created_at=now,
        expires_at=now + timedelta(minutes=5)
    )

    try:
        db.add(session)
        db.flush()

        payment = Payment(
            merchant_id=merchant.id,
            payment_session_id=session.id,
            amount_paise=data.amount_paise,
            currency=data.currency,
            status="created"
        )

        db.add(payment)
        db.flush()

        record_event(
            db=db,
            merchant_id=merchant.id,
            payment_id=payment.id,
            session_id=session.id,
            event_type="checkout_session_created",
            description="Sandbox checkout session and linked payment created."
        )

        db.commit()
        db.refresh(session)
        db.refresh(payment)

    except Exception:
        db.rollback()
        raise

    return {
        "session_id": session.id,
        "payment_id": payment.id,
        "amount_paise": session.amount_paise,
        "currency": session.currency,
        "status": session.status,
        "mode": "sandbox",
        "expires_at": session.expires_at.isoformat(),
        "checkout_path": f"/checkout.html?session_id={session.id}"
    }


# =================================
# MERCHANT EVENT HISTORY
# =================================

@router.get("/events")
def get_payment_events(
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(
        get_current_merchant_from_api_key
    )
):
    events = (
        db.query(PaymentEvent)
        .filter(PaymentEvent.merchant_id == merchant.id)
        .order_by(PaymentEvent.created_at.desc())
        .limit(100)
        .all()
    )

    return {
        "mode": "sandbox",
        "total": len(events),
        "events": [
            {
                "event_id": event.id,
                "payment_id": event.payment_id,
                "session_id": event.session_id,
                "event_type": event.event_type,
                "description": event.description,
                "source": event.source,
                "created_at": event.created_at.isoformat()
            }
            for event in events
        ]
    }


# =================================
# PUBLIC CHECKOUT SESSION
# =================================

@router.get("/sessions/{session_id}")
def get_payment_session(
    session_id: str,
    db: Session = Depends(get_db)
):
    session = get_session_or_404(db, session_id)

    expire_session_if_needed(db, session)

    return {
        "session_id": session.id,
        "business_name": session.merchant.business_name,
        "amount_paise": session.amount_paise,
        "currency": session.currency,
        "status": session.status,
        "expires_at": session.expires_at.isoformat(),
        "mode": "sandbox"
    }


# =================================
# SANDBOX QR GENERATION
# =================================

@router.get("/qr-demo/{session_id}")
def generate_demo_qr(
    session_id: str,
    db: Session = Depends(get_db)
):
    session = get_session_or_404(db, session_id)

    expire_session_if_needed(db, session)

    if session.status != "created":
        raise HTTPException(
            status_code=410,
            detail="Checkout session is no longer active"
        )

    demo_data = (
        "PAYNOVA SANDBOX ONLY - NOT A REAL PAYMENT\n"
        f"SESSION: {session.id}\n"
        f"AMOUNT: {session.amount_paise} PAISE\n"
        f"CURRENCY: {session.currency}\n"
        f"EXPIRES: {session.expires_at.isoformat()}"
    )

    qr_image = generate_qr(demo_data)

    return {
        "status": "success",
        "type": "sandbox",
        "session_id": session.id,
        "amount_paise": session.amount_paise,
        "currency": session.currency,
        "qr_image": qr_image,
        "message": "Sandbox QR generated. No money was collected."
    }


# =================================
# GET PAYMENT
# =================================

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

    if payment.payment_session_id:
        session = db.query(PaymentSession).filter(
            PaymentSession.id == payment.payment_session_id
        ).first()

        if session:
            expire_session_if_needed(db, session)

    return {
        "payment_id": payment.id,
        "payment_session_id": payment.payment_session_id,
        "amount_paise": payment.amount_paise,
        "currency": payment.currency,
        "status": payment.status,
        "mode": "sandbox"
                                 }
  
