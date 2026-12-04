from pathlib import Path
from fastapi.responses import FileResponse
from fastapi import FastAPI

from app.database import Base, engine
from app import models

from app.auth import router as auth_router
from app.payments import router as payments_router
from app.api_keys import router as api_keys_router

app = FastAPI(
    title="PayNova API",
    description="Payment Infrastructure Platform",
    version="1.0.0"
)

Base.metadata.create_all(bind=engine)

app.include_router(auth_router)
app.include_router(payments_router)
app.include_router(api_keys_router)


@app.get("/")
async def home():
    index_file = Path(__file__).resolve().parent.parent / "index.html"
    return FileResponse(index_file)
@app.get("/dashboard.html")
async def dashboard():
    dashboard_file = Path(__file__).resolve().parent.parent / "dashboard.html"
    return FileResponse(dashboard_file)

@app.get("/health")
async def health():
    return {"status": "healthy"}
    
