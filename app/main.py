
from fastapi import FastAPI

app = FastAPI(
    title="Agriculture Pricing Engine",
    description="A configuration-driven pricing engine for agricultural products.",
    version="1.0.0",
)


@app.get("/")
def root():
    return {
        "message": "Agriculture Pricing Engine API is running!",
        "status": "success",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
    }
