
import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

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
# OFFICIAL PAYNOVA PRICING
# ==================================

PLAN_CONFIG = {
    "starter": {
        "monthly_price_paise": 4900,
        "transaction_fee_paise_per_rupee": 5
    },
    "growth": {
        "monthly_price_paise": 9900,
        "transaction_fee_paise_per_rupee": 4
    },
    "business": {
        "monthly_price_paise": 29900,
        "transaction_fee_paise_per_rupee": 0
    }
}


# ==================================
# GET AVAILABLE PLANS
# ==================================

@router.get("/plans")
def get_subscription_plans():

    return {
        "currency": "INR",
        "billing_period": "monthly",
        "plans": [
            {
                "name": name,
                "monthly_price_paise": config["monthly_price_paise"],
                "monthly_price_rupees": (
                    config["monthly_price_paise"] / 100
                ),
                "transaction_fee_paise_per_rupee": (
                    config["transaction_fee_paise_per_rupee"]
                )
            }
            for name, config in PLAN_CONFIG.items()
        ],
        "note": (
            "Third-party payment provider charges and applicable "
            "taxes may apply separately."
        )
    }


# ==================================
# GET CURRENT SUBSCRIPTION
# ==================================

@router.get(
    "/me",
    response_model=SubscriptionResponse | None
)
def get_my_subscription(
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):

    return (
        db.query(MerchantSubscription)
        .filter(
            MerchantSubscription.merchant_id == merchant.id
        )
        .order_by(
            MerchantSubscription.created_at.desc()
        )
        .first()
    )


# ==================================
# SELECT SUBSCRIPTION PLAN
# ==================================

@router.post(
    "/select",
    response_model=SubscriptionResponse
)
def select_subscription(
    data: SubscriptionCreate,
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):

    plan_name = data.plan_name.strip().lower()

    if plan_name not in PLAN_CONFIG:
        raise HTTPException(
            status_code=400,
            detail="Invalid subscription plan."
        )

    try:
        # Lock merchant row to reduce concurrent subscription changes.
        locked_merchant = (
            db.query(Merchant)
            .filter(Merchant.id == merchant.id)
            .with_for_update()
            .first()
        )

        if not locked_merchant:
            raise HTTPException(
                status_code=404,
                detail="Merchant not found."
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
            .order_by(
                MerchantSubscription.created_at.desc()
            )
            .first()
        )

        if subscription:
            subscription.plan_name = plan_name

        else:
            subscription = MerchantSubscription(
                merchant_id=merchant.id,
                plan_name=plan_name,
                status="pending",
                started_at=None,
                expires_at=None
            )

            db.add(subscription)

        db.commit()
        db.refresh(subscription)

        return subscription

    except HTTPException:
        db.rollback()
        raise

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not save subscription selection."
        )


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

    try:
        locked_merchant = (
            db.query(Merchant)
            .filter(Merchant.id == merchant.id)
            .with_for_update()
            .first()
        )

        if not locked_merchant:
            raise HTTPException(
                status_code=404,
                detail="Merchant not found."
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
            .order_by(
                MerchantSubscription.created_at.desc()
            )
            .first()
        )

        if not subscription:
            raise HTTPException(
                status_code=404,
                detail="No pending subscription found."
            )

        plan_name = subscription.plan_name.strip().lower()

        plan = PLAN_CONFIG.get(plan_name)

        if not plan:
            raise HTTPException(
                status_code=400,
                detail="Invalid subscription plan."
            )

        amount_paise = plan["monthly_price_paise"]

        now = datetime.now(timezone.utc)

        billing = BillingRecord(
            merchant_id=merchant.id,
            amount_paise=amount_paise,
            billing_type="subscription_sandbox",
            status="sandbox_simulated",
            description=(
                f"Sandbox simulation for {plan_name} plan."
            )
        )

        db.add(billing)

        subscription.plan_name = plan_name
        subscription.status = "active"
        subscription.started_at = now
        subscription.expires_at = now + timedelta(days=30)

        db.commit()
        db.refresh(subscription)

        return {
            "status": "active",
            "plan_name": plan_name,
            "mode": "sandbox",
            "billing_status": "sandbox_simulated",
            "amount_paise": amount_paise,
            "amount_rupees": amount_paise / 100,
            "transaction_fee_paise_per_rupee": (
                plan["transaction_fee_paise_per_rupee"]
            ),
            "real_money_collected": False,
            "message": (
                "Sandbox subscription simulation successful."
            )
        }

    except HTTPException:
        db.rollback()
        raise

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Sandbox subscription confirmation failed."
        )
      
