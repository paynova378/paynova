
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.database import Base, engine
from app import models

from app.auth import router as auth_router
from app.payments import router as payments_router
from app.api_keys import router as api_keys_router
from app.balance import router as balance_router
from app.bank_accounts import router as bank_accounts_router
from app.withdrawals import router as withdrawals_router

app = FastAPI(
    title="PayNova API",
    description="Payment Infrastructure Platform",
    version="1.0.0"
)

# Create database tables
Base.metadata.create_all(bind=engine)

# Register API routers
app.include_router(auth_router)
app.include_router(payments_router)
app.include_router(api_keys_router)
app.include_router(balance_router)
app.include_router(bank_accounts_router)
app.include_router(withdrawals_router)

# Home page
@app.get("/")
async def home():
    index_file = Path(__file__).resolve().parent.parent / "index.html"
    return FileResponse(index_file)


# Merchant dashboard
@app.get("/dashboard.html")
async def dashboard():
    dashboard_file = Path(__file__).resolve().parent.parent / "dashboard.html"
    return FileResponse(dashboard_file)


# Customer checkout page
@app.get("/checkout.html")
async def checkout():
    checkout_file = Path(__file__).resolve().parent.parent / "checkout.html"
    return FileResponse(checkout_file)


# Health check
@app.get("/health")
async def health():
    return {"status": "healthy"}
  
