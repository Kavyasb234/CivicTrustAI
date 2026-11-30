from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.routers.classification import router as classification_router
from backend.auth import router as auth_router
from backend.routers.officer import router as officer_router
from backend.routers.complaints import router as complaints_router
app = FastAPI(
    title="CivicTrust AI",
    description="Intelligent Civic Issue Reporting and Evidence Monitoring Platform",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
   
    allow_origins=[
    "http://localhost:5173",
    "http://localhost:5175",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5175",
],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    return {
        "message": "Welcome to CivicTrust AI API",
        "status": "Running"
    }

@app.get("/health")
def health_check():
    return {"status": "healthy"}

app.include_router(classification_router)
app.include_router(auth_router)
app.include_router(officer_router)
app.include_router(complaints_router)