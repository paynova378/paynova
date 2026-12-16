
import hashlib
import hmac

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ApiKey, Merchant


api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False
)


def get_current_merchant_from_api_key(
    api_key: str = Depends(api_key_header),
    db: Session = Depends(get_db)
):
    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="API key required"
        )

    api_key = api_key.strip()

    if not api_key or len(api_key) > 256:
        raise HTTPException(
            status_code=401,
            detail="Invalid API key"
        )

    key_hash = hashlib.sha256(
        api_key.encode("utf-8")
    ).hexdigest()

    stored_key = (
        db.query(ApiKey)
        .filter(
            ApiKey.key_hash == key_hash,
            ApiKey.is_active.is_(True),
            ApiKey.revoked_at.is_(None)
        )
        .first()
    )

    if not stored_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid or inactive API key"
        )

    merchant = (
        db.query(Merchant)
        .filter(Merchant.id == stored_key.merchant_id)
        .first()
    )

    if not merchant:
        raise HTTPException(
            status_code=401,
            detail="Merchant account not found"
        )

    # Only active merchant accounts can process API payments.
    if (
        merchant.account_status != "active"
        or not merchant.is_account_active
        or merchant.verification_status != "verified"
    ):
        raise HTTPException(
            status_code=403,
            detail="Merchant account is not authorised for payment processing."
        )

    return merchant
  
