
import os
import secrets
import hashlib
import logging

from jose import jwt, JWTError
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.security import (
    create_access_token,
    verify_password,
    JWT_SECRET,
    JWT_ALGORITHM
)
from app.models import PlatformLedgerEntry


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin",
    tags=["Admin"]
)

bearer_scheme = HTTPBearer()


class AdminLogin(BaseModel):
    email: str
    password: str


@router.post("/login")
def admin_login(data: AdminLogin):

    admin_email = os.getenv("PAYNOVA_ADMIN_EMAIL")
    password_hash = os.getenv("PAYNOVA_ADMIN_PASSWORD_HASH")

    # Safe diagnostics: never log credentials or hash values.
    logger.info("ADMIN EMAIL SET: %s", bool(admin_email))
    logger.info("ADMIN HASH SET: %s", bool(password_hash))
    logger.info("ADMIN HASH LENGTH: %s", len(password_hash or ""))

    logger.info(
        "ADMIN HASH FORMAT VALID: %s",
        bool(
            password_hash
            and password_hash.startswith(("$2a$", "$2b$", "$2y$"))
            and len(password_hash) == 60
        )
    )

    if not admin_email or not password_hash:
        raise HTTPException(
            status_code=503,
            detail="Admin authentication is not configured."
        )

    email_valid = secrets.compare_digest(
        data.email.strip().lower(),
        admin_email.strip().lower()
    )
logger.info("ADMIN EMAIL MATCH: %s", email_valid)
    try:
        password_valid = verify_password(
            data.password,
            password_hash
        )
    except Exception:
        logger.exception("Admin password verification failed.")
        password_valid = False
logger.info("ADMIN PASSWORD MATCH: %s", password_valid)
    if not email_valid or not password_valid:
        raise HTTPException(
            status_code=401,
            detail="Invalid admin credentials."
        )

    token = create_access_token(
        f"admin:{admin_email.strip().lower()}"
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "message": "Admin login successful."
    }


def require_admin(
    credentials: HTTPAuthorizationCredentials = Depends(
        bearer_scheme
    )
):
    try:
        payload = jwt.decode(
            credentials.credentials,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM]
        )

        subject = payload.get("sub")
        admin_email = os.getenv("PAYNOVA_ADMIN_EMAIL")

        if not admin_email:
            raise HTTPException(
                status_code=503,
                detail="Admin authentication is not configured."
            )

        expected_subject = (
            f"admin:{admin_email.strip().lower()}"
        )

        if not subject or not secrets.compare_digest(
            subject,
            expected_subject
        ):
            raise HTTPException(
                status_code=403,
                detail="Admin access required."
            )

        return subject

    except JWTError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired admin token."
        )


@router.get("/revenue")
def get_admin_revenue(
    admin=Depends(require_admin),
    db: Session = Depends(get_db)
):

    entries = (
        db.query(PlatformLedgerEntry)
        .order_by(
            PlatformLedgerEntry.created_at.desc()
        )
        .all()
    )

    total_paise = (
        db.query(
            func.coalesce(
                func.sum(PlatformLedgerEntry.amount_paise),
                0
            )
        )
        .filter(
            PlatformLedgerEntry.entry_type == "platform_revenue"
        )
        .scalar()
    )

    return {
        "mode": "sandbox",
        "currency": "INR",
        "total_platform_revenue_paise": total_paise,
        "total_platform_revenue_rupees": round(
            total_paise / 100, 2
        ),
        "total_entries": len(entries),
        "entries": [
            {
                "reference_id": entry.reference_id,
                "entry_type": entry.entry_type,
                "amount_paise": entry.amount_paise,
                "amount_rupees": entry.amount_paise / 100,
                "description": entry.description,
                "source": entry.source,
                "created_at": (
                    entry.created_at.isoformat()
                    if entry.created_at else None
                )
            }
            for entry in entries
        ]
    }

