
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from jose import jwt, JWTError

from app.database import get_db
from app.models import Merchant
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
        business_name=data.business_name.strip(),
        email=email,
        password_hash=hash_password(data.password)
    )

    db.add(merchant)

    try:
        db.commit()
        db.refresh(merchant)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Email already registered"
        )

    return merchant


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


@router.get("/me", response_model=MerchantResponse)
def get_my_profile(
    merchant: Merchant = Depends(get_current_merchant)
):
    return merchant
