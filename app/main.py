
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


app = FastAPI(
    title="PayNova API",
    description="Payment Infrastructure Platform",
    version="1.0.0"
)


# ==================================
# CREATE DATABASE TABLES
# ==================================

Base.metadata.create_all(bind=engine)


# ==================================
# DATABASE MIGRATIONS
# ==================================

def migrate_merchant_columns():

    new_columns = {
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

    inspector = inspect(engine)

    existing_columns = {
        column["name"]
        for column in inspector.get_columns("merchants")
    }

    with engine.begin() as connection:

        for column_name, column_type in new_columns.items():

            if column_name not in existing_columns:

                connection.execute(
                    text(
                        f"ALTER TABLE merchants "
                        f"ADD COLUMN {column_name} {column_type}"
                    )
                )


def migrate_payment_session_link():

    inspector = inspect(engine)

    existing_columns = {
        column["name"]
        for column in inspector.get_columns("payments")
    }

    if "payment_session_id" not in existing_columns:

        with engine.begin() as connection:

            connection.execute(
                text(
                    "ALTER TABLE payments "
                    "ADD COLUMN payment_session_id VARCHAR NULL"
                )
            )

    # Create a unique index so one session cannot be linked
    # to multiple payment records.
    with engine.begin() as connection:

        connection.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "ix_payments_payment_session_id "
                "ON payments (payment_session_id)"
            )
        )


migrate_merchant_columns()
migrate_payment_session_link()


# ==================================
# REGISTER API ROUTERS
# ==================================

app.include_router(auth_router)
app.include_router(payments_router)
app.include_router(api_keys_router)
app.include_router(balance_router)
app.include_router(bank_accounts_router)
app.include_router(withdrawals_router)
app.include_router(subscriptions_router)


# ==================================
# HOME PAGE
# ==================================

@app.get("/")
async def home():

    index_file = (
        Path(__file__).resolve().parent.parent / "index.html"
    )

    return FileResponse(index_file)


# ==================================
# MERCHANT DASHBOARD
# ==================================

@app.get("/dashboard.html")
async def dashboard():

    dashboard_file = (
        Path(__file__).resolve().parent.parent / "dashboard.html"
    )

    return FileResponse(dashboard_file)


# ==================================
# CUSTOMER CHECKOUT PAGE
# ==================================

@app.get("/checkout.html")
async def checkout():

    checkout_file = (
        Path(__file__).resolve().parent.parent / "checkout.html"
    )

    return FileResponse(checkout_file)


# ==================================
# MERCHANT BALANCE PAGE
# ==================================

@app.get("/balance.html")
async def balance_page():

    page = (
        Path(__file__).resolve().parent.parent / "balance.html"
    )

    return FileResponse(page)


# ==================================
# BANK ACCOUNTS PAGE
# ==================================

@app.get("/bank-accounts.html")
async def bank_accounts_page():

    page = (
        Path(__file__).resolve().parent.parent / "bank-accounts.html"
    )

    return FileResponse(page)


# ==================================
# WITHDRAWALS PAGE
# ==================================

@app.get("/withdrawals.html")
async def withdrawals_page():

    page = (
        Path(__file__).resolve().parent.parent / "withdrawals.html"
    )

    return FileResponse(page)


# ==================================
# SUBSCRIPTION PAGE
# ==================================

@app.get("/subscription.html")
async def subscription_page():

    page = (
        Path(__file__).resolve().parent.parent / "subscription.html"
    )

    return FileResponse(page)


# ==================================
# HEALTH CHECK
# ==================================

@app.get("/health")
async def health():

    return {"status": "healthy"}
  
