from fastapi import FastAPI

app = FastAPI(
    title="PayNova",
    description="Payment Infrastructure API",
    version="1.0.0"
)

@app.get("/")
async def home():
    return {
        "name": "PayNova",
        "status": "operational",
        "message": "Welcome to PayNova API"
    }

@app.get("/health")
async def health():
    return {"status": "healthy"}
