
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from jose import jwt, JWTError

from app.database import get_db
from app.models import Merchant, LedgerAccount
from app.schemas import (
    MerchantRegister,
    MerchantLogin,
    MerchantResponse,
    TokenResponse
)
from app.security import (
    hash_password,
    verify_password,
    create_access_token,
    JWT_SECRET,
    JWT_ALGORITHM
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

bearer = HTTPBearer()


# ==================================
# REGISTER MERCHANT
# ==================================

@router.post("/register", response_model=MerchantResponse)
def register(data: MerchantRegister, db: Session = Depends(get_db)):

    email = data.email.strip().lower()

    existing = db.query(Merchant).filter(
        Merchant.email == email
    ).first()

    if existing:
        raise HTTPException(
            status_code=409,
            detail="Email already registered"
        )

    merchant = Merchant(
        full_name=data.full_name.strip(),
        business_name=data.business_name.strip(),
        email=email,
        phone=data.phone.strip(),
        password_hash=hash_password(data.password),

        business_type=data.business_type,
        other_business_type=(
            data.other_business_type.strip()
            if data.other_business_type else None
        ),

        business_category=data.business_category.strip(),
        business_description=data.business_description,
        operating_mode=data.operating_mode,

        country=data.country.strip(),
        state=data.state.strip(),
        city=data.city.strip(),

        business_address=data.business_address or None,
        website=data.website or None,
        expected_monthly_volume=data.expected_monthly_volume or None
    )

    try:
        db.add(merchant)

        # Generate the merchant ID before creating its ledger account.
        db.flush()

        merchant_ledger_account = LedgerAccount(
            account_code=f"MERCHANT_PAYABLE_{merchant.id}",
            account_name=f"{merchant.business_name} Merchant Payable",
            account_type="liability",
            owner_type="merchant",
            owner_id=merchant.id,
            currency=merchant.account_currency,
            status="active"
        )

        db.add(merchant_ledger_account)

        # Both records are committed together.
        db.commit()
        db.refresh(merchant)

        return merchant

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Registration conflict. Please check your details."
        )

    except SQLAlchemyError:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to create merchant account."
        )


# ==================================
# LOGIN MERCHANT
# ==================================

@router.post("/login", response_model=TokenResponse)
def login(data: MerchantLogin, db: Session = Depends(get_db)):

    email = data.email.strip().lower()

    merchant = db.query(Merchant).filter(
        Merchant.email == email
    ).first()

    if not merchant or not verify_password(
        data.password,
        merchant.password_hash
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    token = create_access_token(merchant.id)

    return {
        "access_token": token,
        "token_type": "bearer"
    }


# ==================================
# CURRENT MERCHANT
# ==================================

def get_current_merchant(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db)
):

    try:
        payload = jwt.decode(
            credentials.credentials,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM]
        )

        merchant_id = payload.get("sub")

        if not merchant_id:
            raise HTTPException(
                status_code=401,
                detail="Invalid authentication token"
            )

    except JWTError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    merchant = db.query(Merchant).filter(
        Merchant.id == merchant_id
    ).first()

    if not merchant:
        raise HTTPException(
            status_code=401,
            detail="Merchant not found"
        )

    return merchant


# ==================================
# MERCHANT PROFILE
# ==================================

@router.get("/me", response_model=MerchantResponse)
def get_my_profile(
    merchant: Merchant = Depends(get_current_merchant)
):
    return merchant
  
