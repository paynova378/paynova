import hashlib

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

    key_hash = hashlib.sha256(
        api_key.encode()
    ).hexdigest()

    stored_key = db.query(ApiKey).filter(
        ApiKey.key_hash == key_hash,
        ApiKey.is_active == True
    ).first()

    if not stored_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid or inactive API key"
        )

    merchant = db.query(Merchant).filter(
        Merchant.id == stored_key.merchant_id
    ).first()

    if not merchant:
        raise HTTPException(
            status_code=401,
            detail="Merchant not found"
        )

    return merchant
