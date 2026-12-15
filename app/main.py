
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from sqlalchemy import inspect, text

from app.database import Base, engine
from app import models

from app.auth import router as auth_router
from app.payments import router as payments_router
from app.api_keys import router as api_keys_router
from app.balance import router as balance_router
from app.bank_accounts import router as bank_accounts_router
from app.withdrawals import router as withdrawals_router
from app.subscriptions import router as subscriptions_router
from app.webhooks import router as webhooks_router
from app.admin import router as admin_router
from app.accounts import router as accounts_router

app = FastAPI(
    title="PayNova API",
    description="Payment Infrastructure Platform",
    version="1.0.0"
)


# ==================================
# DATABASE INITIALIZATION
# ==================================

Base.metadata.create_all(bind=engine)


# ==================================
# MERCHANT COLUMN MIGRATION
# ==================================

def migrate_merchant_columns():
    inspector = inspect(engine)

    if "merchants" not in inspector.get_table_names():
        return

    columns = [
        column["name"]
        for column in inspector.get_columns("merchants")
    ]

    migrations = {
        "full_name": "VARCHAR(150)",
        "phone": "VARCHAR(30)",
        "business_type": "VARCHAR(100)",
        "other_business_type": "VARCHAR(150)",
        "business_category": "VARCHAR(150)",
        "business_description": "VARCHAR(1000)",
        "operating_mode": "VARCHAR(30)",
        "country": "VARCHAR(100)",
        "state": "VARCHAR(100)",
        "city": "VARCHAR(100)",
        "business_address": "VARCHAR(255)",
        "website": "VARCHAR(255)",
        "expected_monthly_volume": "VARCHAR(100)"
    }

    with engine.begin() as connection:
        for column_name, column_type in migrations.items():
            if column_name not in columns:
                connection.execute(
                    text(
                        f"ALTER TABLE merchants "
                        f"ADD COLUMN {column_name} {column_type}"
                    )
                )


# ==================================
# PAYMENT SESSION MIGRATION
# ==================================

def migrate_payment_session_link():
    inspector = inspect(engine)

    if "payments" not in inspector.get_table_names():
        return

    columns = [
        column["name"]
        for column in inspector.get_columns("payments")
    ]

    with engine.begin() as connection:
        if "payment_session_id" not in columns:
            connection.execute(
                text(
                    "ALTER TABLE payments "
                    "ADD COLUMN payment_session_id VARCHAR"
                )
            )

    inspector = inspect(engine)

    indexes = [
        index["name"]
        for index in inspector.get_indexes("payments")
    ]

    if "ix_payments_payment_session_id" not in indexes:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "CREATE UNIQUE INDEX "
                    "ix_payments_payment_session_id "
                    "ON payments (payment_session_id)"
                )
            )


# ==================================
# WEBHOOK SECRET MIGRATION
# ==================================

def migrate_webhook_secret_column():
    inspector = inspect(engine)

    if "webhook_endpoints" not in inspector.get_table_names():
        return

    columns = [
        column["name"]
        for column in inspector.get_columns("webhook_endpoints")
    ]

    if "secret_encrypted" not in columns:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE webhook_endpoints "
                    "ADD COLUMN secret_encrypted VARCHAR(1024)"
                )
            )


# ==================================
# PAYMENT IDEMPOTENCY MIGRATION
# ==================================

def migrate_payment_idempotency():

    inspector = inspect(engine)

    if "payments" not in inspector.get_table_names():
        return

    columns = [
        column["name"]
        for column in inspector.get_columns("payments")
    ]

    with engine.begin() as connection:

        if "idempotency_key" not in columns:
            connection.execute(
                text(
                    "ALTER TABLE payments "
                    "ADD COLUMN idempotency_key VARCHAR(128)"
                )
            )

        if "request_fingerprint" not in columns:
            connection.execute(
                text(
                    "ALTER TABLE payments "
                    "ADD COLUMN request_fingerprint VARCHAR(64)"
                )
            )

        constraints = inspect(connection).get_unique_constraints(
            "payments"
        )

        constraint_names = [
            item["name"] for item in constraints
        ]

        if "uq_payment_merchant_idempotency" not in constraint_names:

            duplicates = connection.execute(
                text("""
                    SELECT merchant_id, idempotency_key
                    FROM payments
                    WHERE idempotency_key IS NOT NULL
                    GROUP BY merchant_id, idempotency_key
                    HAVING COUNT(*) > 1
                """)
            ).fetchall()

            if duplicates:
                raise RuntimeError(
                    "Duplicate idempotency keys found. "
                    "Migration stopped safely."
                )

            connection.execute(
                text("""
                    ALTER TABLE payments
                    ADD CONSTRAINT uq_payment_merchant_idempotency
                    UNIQUE (merchant_id, idempotency_key)
                """)
            )


# ==================================
# RUN MIGRATIONS
# ==================================

migrate_merchant_columns()
migrate_payment_session_link()
migrate_webhook_secret_column()
migrate_payment_idempotency()


# ==================================
# API ROUTERS
# ==================================

app.include_router(auth_router)
app.include_router(payments_router)
app.include_router(api_keys_router)
app.include_router(balance_router)
app.include_router(bank_accounts_router)
app.include_router(withdrawals_router)
app.include_router(subscriptions_router)
app.include_router(webhooks_router)
app.include_router(admin_router)
app.include_router(accounts_router)

# ==================================
# FRONTEND ROUTES
# ==================================

BASE_DIR = Path(__file__).resolve().parent.parent


@app.get("/")
def home():
    return FileResponse(BASE_DIR / "index.html")


@app.get("/dashboard.html")
def dashboard():
    return FileResponse(BASE_DIR / "dashboard.html")


@app.get("/checkout.html")
def checkout():
    return FileResponse(BASE_DIR / "checkout.html")


@app.get("/balance.html")
def balance_page():
    return FileResponse(BASE_DIR / "balance.html")


@app.get("/bank-accounts.html")
def bank_accounts_page():
    return FileResponse(BASE_DIR / "bank-accounts.html")


@app.get("/withdrawals.html")
def withdrawals_page():
    return FileResponse(BASE_DIR / "withdrawals.html")


@app.get("/subscription.html")
def subscription_page():
    return FileResponse(BASE_DIR / "subscription.html")


# ==================================
# HEALTH CHECK
# ==================================

@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "PayNova API",
        "mode": "sandbox"
    }


# ==================================
# TEMPORARY LEDGER VERIFICATION
# ==================================

@app.get("/debug/ledger-check")
def ledger_check():

    inspector = inspect(engine)

    return {
        "table_exists": inspector.has_table(
            "platform_ledger_entries"
        )
}
  
