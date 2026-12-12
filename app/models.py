
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    String,
    DateTime,
    Integer,
    ForeignKey,
    Boolean,
    Text,
    UniqueConstraint
)
from sqlalchemy.orm import relationship

from app.database import Base


def generate_id():
    return str(uuid.uuid4())


def utc_now():
    return datetime.now(timezone.utc)


# ==================================
# MERCHANT
# ==================================

class Merchant(Base):
    __tablename__ = "merchants"

    id = Column(String, primary_key=True, default=generate_id)

    full_name = Column(String(150), nullable=True)
    business_name = Column(String(150), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    phone = Column(String(30), nullable=True)
    password_hash = Column(String(255), nullable=False)

    business_type = Column(String(100), nullable=True)
    other_business_type = Column(String(150), nullable=True)
    business_category = Column(String(150), nullable=True)
    business_description = Column(String(1000), nullable=True)
    operating_mode = Column(String(30), nullable=True)

    country = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    city = Column(String(100), nullable=True)
    business_address = Column(String(255), nullable=True)
    website = Column(String(255), nullable=True)

    expected_monthly_volume = Column(String(100), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    payments = relationship("Payment", back_populates="merchant")

    webhook_endpoints = relationship(
        "WebhookEndpoint",
        back_populates="merchant"
    )


# ==================================
# PAYMENT SESSIONS
# ==================================

class PaymentSession(Base):
    __tablename__ = "payment_sessions"

    id = Column(String, primary_key=True, default=generate_id)

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=False,
        index=True
    )

    amount_paise = Column(Integer, nullable=False)
    currency = Column(String(3), default="INR", nullable=False)
    status = Column(String(30), default="created", nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    expires_at = Column(DateTime(timezone=True), nullable=False)

    merchant = relationship("Merchant")

    payment = relationship(
        "Payment",
        back_populates="payment_session",
        uselist=False
    )


# ==================================
# PAYMENT
# ==================================

class Payment(Base):
    __tablename__ = "payments"

    __table_args__ = (
        UniqueConstraint(
            "merchant_id",
            "idempotency_key",
            name="uq_payment_merchant_idempotency"
        ),
    )

    id = Column(String, primary_key=True, default=generate_id)

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=False,
        index=True
    )

    payment_session_id = Column(
        String,
        ForeignKey("payment_sessions.id"),
        nullable=True,
        unique=True,
        index=True
    )

    amount_paise = Column(Integer, nullable=False)
    currency = Column(String(3), default="INR", nullable=False)
    status = Column(String(30), default="created", nullable=False)

    # Idempotency protection
    idempotency_key = Column(String(128), nullable=True)
    request_fingerprint = Column(String(64), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    merchant = relationship("Merchant", back_populates="payments")

    payment_session = relationship(
        "PaymentSession",
        back_populates="payment"
    )


# ==================================
# API KEYS
# ==================================

class ApiKey(Base):
    __tablename__ = "api_keys"

    id = Column(String, primary_key=True, default=generate_id)

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=False,
        index=True
    )

    key_prefix = Column(String(12), nullable=False)
    key_hash = Column(String(64), unique=True, nullable=False)

    is_active = Column(Boolean, default=True, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )


# ==================================
# BALANCE TRANSACTIONS
# ==================================

class BalanceTransaction(Base):
    __tablename__ = "balance_transactions"

    id = Column(String, primary_key=True, default=generate_id)

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=False,
        index=True
    )

    amount_paise = Column(Integer, nullable=False)
    transaction_type = Column(String(30), nullable=False)
    description = Column(String(255), nullable=True)

    source = Column(String(30), default="demo", nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    merchant = relationship("Merchant")


# ==================================
# MERCHANT BANK ACCOUNTS
# ==================================

class MerchantBankAccount(Base):
    __tablename__ = "merchant_bank_accounts"

    id = Column(String, primary_key=True, default=generate_id)

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=False,
        index=True
    )

    bank_name = Column(String(100), nullable=False)
    account_holder_name = Column(String(150), nullable=False)
    account_last4 = Column(String(4), nullable=False)
    ifsc_code = Column(String(11), nullable=False)

    verification_status = Column(
        String(30),
        default="pending",
        nullable=False
    )

    is_primary = Column(Boolean, default=True, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    merchant = relationship("Merchant")


# ==================================
# WITHDRAWALS
# ==================================

class Withdrawal(Base):
    __tablename__ = "withdrawals"

    id = Column(String, primary_key=True, default=generate_id)

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=False,
        index=True
    )

    bank_account_id = Column(
        String,
        ForeignKey("merchant_bank_accounts.id"),
        nullable=False
    )

    amount_paise = Column(Integer, nullable=False)

    status = Column(
        String(30),
        default="demo_not_processed",
        nullable=False
    )

    source = Column(String(30), default="demo", nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    merchant = relationship("Merchant")
    bank_account = relationship("MerchantBankAccount")


# ==================================
# MERCHANT SUBSCRIPTIONS
# ==================================

class MerchantSubscription(Base):
    __tablename__ = "merchant_subscriptions"

    id = Column(String, primary_key=True, default=generate_id)

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=False,
        index=True
    )

    plan_name = Column(String(30), default="starter", nullable=False)
    status = Column(String(30), default="pending", nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    merchant = relationship("Merchant")


# ==================================
# BILLING RECORDS
# ==================================

class BillingRecord(Base):
    __tablename__ = "billing_records"

    id = Column(String, primary_key=True, default=generate_id)

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=False,
        index=True
    )

    amount_paise = Column(Integer, nullable=False)
    billing_type = Column(String(30), nullable=False)
    status = Column(String(30), default="pending", nullable=False)
    description = Column(String(255), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    merchant = relationship("Merchant")


# ==================================
# PAYMENT EVENT HISTORY
# ==================================

class PaymentEvent(Base):
    __tablename__ = "payment_events"

    id = Column(String, primary_key=True, default=generate_id)

    payment_id = Column(
        String,
        ForeignKey("payments.id"),
        nullable=True,
        index=True
    )

    session_id = Column(
        String,
        ForeignKey("payment_sessions.id"),
        nullable=True,
        index=True
    )

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=False,
        index=True
    )

    event_type = Column(String(50), nullable=False)
    description = Column(String(255), nullable=True)

    source = Column(String(30), default="sandbox", nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    merchant = relationship("Merchant")
    payment = relationship("Payment")
    session = relationship("PaymentSession")


# ==================================
# WEBHOOK ENDPOINTS
# ==================================

class WebhookEndpoint(Base):
    __tablename__ = "webhook_endpoints"

    id = Column(String, primary_key=True, default=generate_id)

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=False,
        index=True
    )

    url = Column(String(2048), nullable=False)

    # Legacy hash retained for compatibility
    secret_hash = Column(String(64), nullable=False)

    # Encrypted webhook secret
    secret_encrypted = Column(String(1024), nullable=True)

    is_active = Column(Boolean, default=True, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    merchant = relationship(
        "Merchant",
        back_populates="webhook_endpoints"
    )

    deliveries = relationship(
        "WebhookDelivery",
        back_populates="endpoint"
    )


# ==================================
# WEBHOOK DELIVERY HISTORY
# ==================================

class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"

    id = Column(String, primary_key=True, default=generate_id)

    endpoint_id = Column(
        String,
        ForeignKey("webhook_endpoints.id"),
        nullable=False,
        index=True
    )

    event_id = Column(
        String,
        ForeignKey("payment_events.id"),
        nullable=True,
        index=True
    )

    event_type = Column(String(50), nullable=False)

    status = Column(
        String(30),
        default="pending",
        nullable=False
    )

    attempt_count = Column(Integer, default=0, nullable=False)

    response_code = Column(Integer, nullable=True)
    response_body = Column(Text, nullable=True)

    last_attempt_at = Column(DateTime(timezone=True), nullable=True)
    next_retry_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    endpoint = relationship(
        "WebhookEndpoint",
        back_populates="deliveries"
    )

    event = relationship("PaymentEvent")
  
# ==================================
# PAYNOVA PLATFORM LEDGER
# ==================================

class PlatformLedgerEntry(Base):
    __tablename__ = "platform_ledger_entries"

    id = Column(String, primary_key=True, default=generate_id)

    reference_id = Column(String(100), nullable=False, unique=True)

    entry_type = Column(String(50), nullable=False)

    amount_paise = Column(Integer, nullable=False)

    currency = Column(String(3), default="INR", nullable=False)

    description = Column(String(255), nullable=True)

    source = Column(String(30), default="sandbox", nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )
