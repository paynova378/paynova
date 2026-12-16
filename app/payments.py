from app.ledger import record_platform_revenue
import hashlib
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.database import get_db
from app.models import (
    Payment,
    PaymentSession,
    PaymentEvent,
    Merchant,
    MerchantSubscription,
    BalanceTransaction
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


def create_request_fingerprint(data):
    request_data = {
        "amount_paise": data.amount_paise,
        "currency": data.currency
    }

    canonical_data = json.dumps(
        request_data,
        sort_keys=True,
        separators=(",", ":")
    )

    return hashlib.sha256(
        canonical_data.encode("utf-8")
    ).hexdigest()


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


def payment_response(payment, replayed=False):
    return {
        "payment_id": payment.id,
        "payment_session_id": payment.payment_session_id,
        "amount_paise": payment.amount_paise,
        "currency": payment.currency,
        "status": payment.status,
        "mode": "sandbox",
        "idempotent_replay": replayed
    }



def calculate_platform_fee(
    amount_paise: int,
    plan_name: str
) -> int:
    fee_rates = {
        "starter": 5,
        "growth": 4,
        "business": 0
    }

    rate = fee_rates.get(plan_name.strip().lower())

    if rate is None:
        raise ValueError("Invalid subscription plan")

    return (amount_paise * rate) // 100
    
    }

    rate = fee_rates.get(plan_name.strip().lower())

    if rate is None:
        raise ValueError("Invalid subscription plan")

    return (amount_paise * rate) // 100
    
    }

    rate = fee_rates.get(plan_name.lower())

    if rate is None:
        raise ValueError("Invalid subscription plan")

    return (amount_paise * rate) // 100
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
# WITH IDEMPOTENCY
# =================================

@router.post("/create")
def create_payment(
    data: PaymentCreate,
    idempotency_key: str = Header(
        default=None,
        alias="Idempotency-Key"
    ),
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(
        get_current_merchant_from_api_key
    )
):
    fingerprint = create_request_fingerprint(data)

    if idempotency_key is not None:

        idempotency_key = idempotency_key.strip()

        if not idempotency_key or len(idempotency_key) > 128:
            raise HTTPException(
                status_code=400,
                detail="Idempotency-Key must contain 1 to 128 characters."
            )

        existing_payment = db.query(Payment).filter(
            Payment.merchant_id == merchant.id,
            Payment.idempotency_key == idempotency_key
        ).first()

        if existing_payment:

            if existing_payment.request_fingerprint != fingerprint:
                raise HTTPException(
                    status_code=409,
                    detail="This Idempotency-Key was already used with a different request."
                )

            return payment_response(
                existing_payment,
                replayed=True
            )

    payment = Payment(
        merchant_id=merchant.id,
        amount_paise=data.amount_paise,
        currency=data.currency,
        status="created",
        idempotency_key=idempotency_key,
        request_fingerprint=(
            fingerprint if idempotency_key else None
        )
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

    except IntegrityError:

        db.rollback()

        # Another simultaneous request may have used this key.
        if idempotency_key:

            existing_payment = db.query(Payment).filter(
                Payment.merchant_id == merchant.id,
                Payment.idempotency_key == idempotency_key
            ).first()

            if existing_payment:

                if existing_payment.request_fingerprint != fingerprint:
                    raise HTTPException(
                        status_code=409,
                        detail="This Idempotency-Key was already used with a different request."
                    )

                return payment_response(
                    existing_payment,
                    replayed=True
                )

        raise

    except Exception:
        db.rollback()
        raise

    return payment_response(payment, replayed=False)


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
  

# =================================
# AUTHENTICATED SANDBOX CONFIRMATION
# =================================



@router.post("/sandbox/{payment_id}/confirm")
def confirm_sandbox_payment(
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

    if payment.status == "succeeded":
        return {
            "payment_id": payment.id,
            "status": "succeeded",
            "message": "Sandbox payment was already confirmed."
        }

    if payment.status != "created":
        raise HTTPException(
            status_code=409,
            detail=f"Payment cannot be confirmed from status: {payment.status}"
        )

    session = None

    if payment.payment_session_id:
        session = db.query(PaymentSession).filter(
            PaymentSession.id == payment.payment_session_id
        ).first()

        if not session or session.status != "created":
            raise HTTPException(
                status_code=409,
                detail="Checkout session is not active."
            )

        if is_session_expired(session):
            expire_session_if_needed(db, session)

            raise HTTPException(
                status_code=409,
                detail="Checkout session has expired."
            )

    try:
        payment.status = "succeeded"

        if session:
            session.status = "succeeded"

        record_event(
            db=db,
            merchant_id=merchant.id,
            payment_id=payment.id,
            session_id=payment.payment_session_id,
            event_type="payment_succeeded",
            description="Sandbox payment manually confirmed. No real money collected."
        )

        fee_paise = 0

        active_subscription = (
            db.query(MerchantSubscription)
            .filter(
                MerchantSubscription.merchant_id == merchant.id,
                MerchantSubscription.status == "active"
            )
            .order_by(
                MerchantSubscription.created_at.desc()
            )
            .first()
        )

        if active_subscription:
            fee_paise = calculate_platform_fee(
                payment.amount_paise,
                active_subscription.plan_name
            )

        # Record sandbox merchant credit
        db.add(
            BalanceTransaction(
                merchant_id=merchant.id,
                amount_paise=payment.amount_paise,
                transaction_type="credit",
                description=f"Sandbox payment credit: {payment.id}",
                source="sandbox"
            )
        )

        # Record sandbox platform fee debit
        if fee_paise > 0:
            db.add(
                BalanceTransaction(
                    merchant_id=merchant.id,
                    amount_paise=fee_paise,
                    transaction_type="debit",
                    description=f"Sandbox platform fee: {payment.id}",
                    source="sandbox"
                )
            )

            record_platform_revenue(
                db=db,
                reference_id=f"payment:{payment.id}:revenue",
                amount_paise=fee_paise,
                description=(
                    f"Sandbox transaction fee - "
                    f"{active_subscription.plan_name}"
                ),
                source="sandbox"
            )

        db.commit()
        db.refresh(payment)

    except Exception:
        db.rollback()
        raise

    return {
        "payment_id": payment.id,
        "amount_paise": payment.amount_paise,
        "currency": payment.currency,
        "status": payment.status,
        "mode": "sandbox",
        "real_money_collected": False,
        "message": "Sandbox payment confirmation successful."
    }
    
