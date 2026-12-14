
import os
import secrets

from jose import jwt, JWTError

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status
)

from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)

from pydantic import BaseModel

from app.security import (
    create_access_token,
    JWT_SECRET,
    JWT_ALGORITHM
)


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
    admin_password = os.getenv("PAYNOVA_ADMIN_PASSWORD")

    if not admin_email or not admin_password:
        raise HTTPException(
            status_code=503,
            detail="Admin authentication is not configured."
        )

    email_valid = secrets.compare_digest(
        data.email.strip().lower(),
        admin_email.strip().lower()
    )

    password_valid = secrets.compare_digest(
        data.password,
        admin_password
    )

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
      
