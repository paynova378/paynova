
import os
import json
import uuid
import hmac
import hashlib
import socket
import ipaddress

from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx

from cryptography.fernet import Fernet, InvalidToken

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    WebhookEndpoint,
    WebhookDelivery
)
from app.api_key_auth import get_current_merchant_from_api_key


router = APIRouter(
    prefix="/webhooks",
    tags=["Webhooks"]
)


MAX_ATTEMPTS = 1
REQUEST_TIMEOUT = 8.0


# ==================================
# ENCRYPTION
# ==================================

def get_fernet():
    key = os.getenv("PAYNOVA_WEBHOOK_ENCRYPTION_KEY")

    if not key:
        raise HTTPException(
            status_code=503,
            detail="Webhook encryption is not configured"
        )

    try:
        return Fernet(key.encode())

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Invalid webhook encryption configuration"
        )


def encrypt_secret(secret: str) -> str:
    return get_fernet().encrypt(
        secret.encode()
    ).decode()


def decrypt_secret(encrypted: str) -> str:
    try:
        return get_fernet().decrypt(
            encrypted.encode()
        ).decode()

    except (InvalidToken, ValueError):
        raise HTTPException(
            status_code=500,
            detail="Unable to decrypt webhook secret"
        )


# ==================================
# URL SECURITY
# ==================================

def validate_webhook_url(url: str):
    try:
        parsed = urlsplit(url)

        if parsed.scheme != "https":
            raise ValueError()

        if not parsed.hostname:
            raise ValueError()

        if parsed.username or parsed.password:
            raise ValueError()

        if parsed.port not in (None, 443):
            raise ValueError()

        hostname = parsed.hostname.lower()

        if (
            hostname == "localhost"
            or hostname.endswith(".localhost")
            or hostname.endswith(".local")
        ):
            raise ValueError()

        try:
            addresses = [
                ipaddress.ip_address(hostname)
            ]

        except ValueError:
            records = socket.getaddrinfo(
                hostname,
                443,
                type=socket.SOCK_STREAM
            )

            addresses = [
                ipaddress.ip_address(record[4][0])
                for record in records
            ]

        if not addresses:
            raise ValueError()

        for address in addresses:
            if not address.is_global:
                raise ValueError()

        return True

    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Webhook URL must use HTTPS and resolve only to public IP addresses on port 443"
        )


# ==================================
# REQUEST SCHEMAS
# ==================================

class WebhookCreate(BaseModel):
    url: str = Field(
        min_length=10,
        max_length=2048
    )


# ==================================
# SIGNATURE GENERATION
# ==================================

def create_signature(payload: bytes, secret: str):
    digest = hmac.new(
        secret.encode(),
        payload,
        hashlib.sha256
    ).hexdigest()

    return "sha256=" + digest


# ==================================
# REGISTER WEBHOOK
# ==================================

@router.post("/register")
def register_webhook(
    data: WebhookCreate,
    merchant=Depends(get_current_merchant_from_api_key),
    db: Session = Depends(get_db)
):
    validate_webhook_url(data.url)

    secret = "pn_whsec_" + uuid.uuid4().hex

    endpoint = WebhookEndpoint(
        merchant_id=merchant.id,
        url=data.url,
        secret_hash=hashlib.sha256(
            secret.encode()
        ).hexdigest(),
        secret_encrypted=encrypt_secret(secret),
        is_active=True
    )

    db.add(endpoint)
    db.commit()
    db.refresh(endpoint)

    return {
        "status": "success",
        "mode": "sandbox",
        "webhook_id": endpoint.id,
        "url": endpoint.url,
        "secret": secret,
        "warning": "Save this secret now. It is shown only once."
    }


# ==================================
# LIST WEBHOOKS
# ==================================

@router.get("/")
def list_webhooks(
    merchant=Depends(get_current_merchant_from_api_key),
    db: Session = Depends(get_db)
):
    endpoints = db.query(WebhookEndpoint).filter(
        WebhookEndpoint.merchant_id == merchant.id
    ).order_by(
        WebhookEndpoint.created_at.desc()
    ).all()

    return {
        "mode": "sandbox",
        "total": len(endpoints),
        "webhooks": [
            {
                "id": item.id,
                "url": item.url,
                "is_active": item.is_active,
                "created_at": item.created_at
            }
            for item in endpoints
        ]
    }


# ==================================
# DISABLE WEBHOOK
# ==================================

@router.delete("/{webhook_id}")
def disable_webhook(
    webhook_id: str,
    merchant=Depends(get_current_merchant_from_api_key),
    db: Session = Depends(get_db)
):
    endpoint = db.query(WebhookEndpoint).filter(
        WebhookEndpoint.id == webhook_id,
        WebhookEndpoint.merchant_id == merchant.id
    ).first()

    if not endpoint:
        raise HTTPException(
            status_code=404,
            detail="Webhook not found"
        )

    endpoint.is_active = False

    db.commit()

    return {
        "status": "success",
        "message": "Webhook disabled"
    }


# ==================================
# SANDBOX TEST DELIVERY
# ==================================

@router.post("/{webhook_id}/test")
def test_webhook(
    webhook_id: str,
    merchant=Depends(get_current_merchant_from_api_key),
    db: Session = Depends(get_db)
):
    endpoint = db.query(WebhookEndpoint).filter(
        WebhookEndpoint.id == webhook_id,
        WebhookEndpoint.merchant_id == merchant.id,
        WebhookEndpoint.is_active == True
    ).first()

    if not endpoint:
        raise HTTPException(
            status_code=404,
            detail="Active webhook not found"
        )

    if not endpoint.secret_encrypted:
        raise HTTPException(
            status_code=400,
            detail="Webhook secret is not configured"
        )

    # Revalidate immediately before sending.
    validate_webhook_url(endpoint.url)

    secret = decrypt_secret(
        endpoint.secret_encrypted
    )

    event_id = str(uuid.uuid4())

    payload_data = {
        "id": event_id,
        "type": "webhook.test",
        "created_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "mode": "sandbox",
        "data": {
            "message": "This is a PayNova sandbox test event.",
            "merchant_id": merchant.id
        }
    }

    payload = json.dumps(
        payload_data,
        separators=(",", ":")
    ).encode()

    signature = create_signature(
        payload,
        secret
    )

    delivery = WebhookDelivery(
        endpoint_id=endpoint.id,
        event_id=None,
        event_type="webhook.test",
        status="pending",
        attempt_count=0
    )

    db.add(delivery)
    db.commit()
    db.refresh(delivery)

    delivery.attempt_count = 1
    delivery.last_attempt_at = datetime.now(timezone.utc)

    try:
        # Redirects are disabled to prevent redirect-based SSRF.
        with httpx.Client(
            timeout=REQUEST_TIMEOUT,
            follow_redirects=False
        ) as client:

            response = client.post(
                endpoint.url,
                content=payload,
                headers={
                    "Content-Type": "application/json",
                    "PayNova-Event": "webhook.test",
                    "PayNova-Signature": signature,
                    "PayNova-Delivery": delivery.id
                }
            )

        delivery.response_code = response.status_code
        delivery.response_body = response.text[:1000]

        if 200 <= response.status_code < 300:
            delivery.status = "delivered"
        else:
            delivery.status = "failed"

    except Exception as exc:
        delivery.status = "failed"
        delivery.response_body = str(exc)[:1000]

    db.commit()
    db.refresh(delivery)

    return {
        "status": delivery.status,
        "mode": "sandbox",
        "delivery_id": delivery.id,
        "event_type": delivery.event_type,
        "attempt_count": delivery.attempt_count,
        "response_code": delivery.response_code,
        "message": (
            "Sandbox webhook delivered"
            if delivery.status == "delivered"
            else "Sandbox webhook delivery failed"
        )
    }


# ==================================
# DELIVERY HISTORY
# ==================================

@router.get("/deliveries/history")
def delivery_history(
    merchant=Depends(get_current_merchant_from_api_key),
    db: Session = Depends(get_db)
):
    deliveries = (
        db.query(WebhookDelivery)
        .join(
            WebhookEndpoint,
            WebhookDelivery.endpoint_id == WebhookEndpoint.id
        )
        .filter(
            WebhookEndpoint.merchant_id == merchant.id
        )
        .order_by(
            WebhookDelivery.created_at.desc()
        )
        .limit(100)
        .all()
    )

    return {
        "mode": "sandbox",
        "total": len(deliveries),
        "deliveries": [
            {
                "id": item.id,
                "endpoint_id": item.endpoint_id,
                "event_type": item.event_type,
                "status": item.status,
                "attempt_count": item.attempt_count,
                "response_code": item.response_code,
                "created_at": item.created_at
            }
            for item in deliveries
        ]
  }
  
