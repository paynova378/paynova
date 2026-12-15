import os
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Merchant,
    MerchantSubscription,
    BillingRecord
)
from app.schemas import (
    SubscriptionCreate,
    SubscriptionResponse
)
from app.auth import get_current_merchant


router = APIRouter(
    prefix="/subscriptions",
    tags=["Subscriptions"]
)


# ==================================
# GET CURRENT SUBSCRIPTION
# ==================================

@router.get("/me", response_model=SubscriptionResponse | None)
def get_my_subscription(
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):

    subscription = (
        db.query(MerchantSubscription)
        .filter(
            MerchantSubscription.merchant_id == merchant.id
        )
        .order_by(MerchantSubscription.created_at.desc())
        .first()
    )

    return subscription


# ==================================
# SELECT A SUBSCRIPTION PLAN
# ==================================

@router.post("/select", response_model=SubscriptionResponse)
def select_subscription(
    data: SubscriptionCreate,
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):

    # Check whether a subscription is already active
    active_subscription = (
        db.query(MerchantSubscription)
        .filter(
            MerchantSubscription.merchant_id == merchant.id,
            MerchantSubscription.status == "active"
        )
        .first()
    )

    if active_subscription:
        raise HTTPException(
            status_code=409,
            detail="An active subscription already exists"
        )

    # Reuse an existing pending selection
    subscription = (
        db.query(MerchantSubscription)
        .filter(
            MerchantSubscription.merchant_id == merchant.id,
            MerchantSubscription.status == "pending"
        )
        .order_by(MerchantSubscription.created_at.desc())
        .first()
    )

    if subscription:
        subscription.plan_name = data.plan_name
    else:
        subscription = MerchantSubscription(
            merchant_id=merchant.id,
            plan_name=data.plan_name,
            status="pending",
            started_at=None,
            expires_at=None
        )

        db.add(subscription)

    try:
        db.commit()
        db.refresh(subscription)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not save subscription selection"
        )

    return subscription
  
# ==================================
# SANDBOX SUBSCRIPTION BILLING
# ==================================

@router.post("/sandbox/confirm")
def confirm_sandbox_subscription(
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):
    if os.getenv("PAYNOVA_ENABLE_SANDBOX_BILLING") != "true":
        raise HTTPException(
            status_code=403,
            detail="Sandbox billing simulation is disabled."
        )

    active_subscription = (
        db.query(MerchantSubscription)
        .filter(
            MerchantSubscription.merchant_id == merchant.id,
            MerchantSubscription.status == "active"
        )
        .first()
    )

    if active_subscription:
        raise HTTPException(
            status_code=409,
            detail="An active subscription already exists."
        )

    subscription = (
        db.query(MerchantSubscription)
        .filter(
            MerchantSubscription.merchant_id == merchant.id,
            MerchantSubscription.status == "pending"
        )
        .order_by(MerchantSubscription.created_at.desc())
        .first()
    )

    if not subscription:
        raise HTTPException(
            status_code=404,
            detail="No pending subscription found."
        )

    plan_prices = {
        "starter": 4900,
        "growth": 9900,
        "business": 29900
    }

    amount_paise = plan_prices.get(subscription.plan_name.lower())

    if amount_paise is None:
        raise HTTPException(
            status_code=400,
            detail="Invalid subscription plan."
        )

    now = datetime.now(timezone.utc)

    billing = BillingRecord(
        merchant_id=merchant.id,
        amount_paise=amount_paise,
        billing_type="subscription_sandbox",
        status="sandbox_simulated",
        description=f"Sandbox simulation for {subscription.plan_name} plan."
    )

    try:
        db.add(billing)

        subscription.status = "active"
        subscription.started_at = now
        subscription.expires_at = now + timedelta(days=30)

        db.commit()
        db.refresh(subscription)

    except Exception:
        db.rollback()
        raise

    return {
        "status": "active",
        "plan_name": subscription.plan_name,
        "mode": "sandbox",
        "billing_status": "sandbox_simulated",
        "amount_paise": amount_paise,
        "real_money_collected": False,
        "message": "Sandbox subscription simulation successful."
    }
