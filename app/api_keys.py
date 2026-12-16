
import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.database import get_db
from app.models import ApiKey, Merchant
from app.auth import get_current_merchant


router = APIRouter(prefix="/api-keys", tags=["API Keys"])


@router.post("/generate")
def generate_key(
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):
    # Generate a cryptographically secure test API key.
    raw_key = "pn_test_" + secrets.token_urlsafe(32)

    key_hash = hashlib.sha256(
        raw_key.encode("utf-8")
    ).hexdigest()

    key_prefix = raw_key[:12]

    api_key = ApiKey(
        merchant_id=merchant.id,
        key_prefix=key_prefix,
        key_hash=key_hash,
        is_active=True
    )

    try:
        db.add(api_key)
        db.commit()
        db.refresh(api_key)

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to generate API key"
        )

    return {
        "message": "Test API key created",
        "key_id": api_key.id,
        "api_key": raw_key,
        "key_prefix": api_key.key_prefix,
        "created_at": api_key.created_at,
        "environment": "sandbox",
        "warning": "Save this key securely. It cannot be retrieved again."
    }


@router.get("/")
def list_api_keys(
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):
    keys = (
        db.query(ApiKey)
        .filter(ApiKey.merchant_id == merchant.id)
        .order_by(ApiKey.created_at.desc())
        .all()
    )

    return {
        "keys": [
            {
                "id": key.id,
                "key_prefix": key.key_prefix,
                "is_active": key.is_active,
                "created_at": key.created_at,
                "revoked_at": key.revoked_at
            }
            for key in keys
        ]
    }


@router.post("/{key_id}/revoke")
def revoke_api_key(
    key_id: str,
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):
    api_key = (
        db.query(ApiKey)
        .filter(
            ApiKey.id == key_id,
            ApiKey.merchant_id == merchant.id
        )
        .with_for_update()
        .first()
    )

    if not api_key:
        raise HTTPException(
            status_code=404,
            detail="API key not found"
        )

    if not api_key.is_active:
        raise HTTPException(
            status_code=409,
            detail="API key is already inactive"
        )

    try:
        api_key.is_active = False
        api_key.revoked_at = __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        )

        db.commit()

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to revoke API key"
        )

    return {
        "message": "API key revoked successfully",
        "key_id": api_key.id,
        "is_active": False
    }
  
