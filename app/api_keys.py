
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
import hashlib
import secrets

from app.database import get_db
from app.models import ApiKey, Merchant
from app.auth import get_current_merchant

router = APIRouter(prefix="/api-keys", tags=["API Keys"])


@router.post("/generate")
def generate_key(
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):
    raw_key = "pn_test_" + secrets.token_urlsafe(32)

    key_hash = hashlib.sha256(
        raw_key.encode()
    ).hexdigest()

    key_prefix = raw_key[:12]

    api_key = ApiKey(
        merchant_id=merchant.id,
        key_prefix=key_prefix,
        key_hash=key_hash
    )

    db.add(api_key)
    db.commit()

    return {
        "message": "API key created",
        "api_key": raw_key,
        "warning": "Save this key securely. It will not be shown again."
    }
  
