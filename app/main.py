
from fastapi import FastAPI
from app.database import Base, engine
from app import models

from app.auth import router as auth_router
from app.payments import router as payments_router

app = FastAPI(
    title="PayNova API",
    description="Payment Infrastructure Platform",
    version="1.0.0"
)

# Development database initialization
Base.metadata.create_all(bind=engine)

# API routes
app.include_router(auth_router)
app.include_router(payments_router)


@app.get("/")
async def home():
    return {
        "name": "PayNova",
        "status": "operational",
        "version": "1.0.0"
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy"
    }
    
