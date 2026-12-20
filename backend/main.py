
from pathlib import Path
import os

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

import database
from backend.routers.classification import router as classification_router
from backend.auth import router as auth_router
from backend.routers.officer import router as officer_router
from backend.routers.complaints import router as complaints_router
from backend.routers.notifications import router as notifications_router


# ============================================================
# UPLOADS DIRECTORY
# ============================================================

UPLOADS_DIR = Path("uploads")
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# FASTAPI APPLICATION
# ============================================================

app = FastAPI(
    title="CivicTrust AI",
    description="Intelligent Civic Issue Reporting and Evidence Monitoring Platform",
    version="1.0.0"
)


@app.on_event("startup")
def initialize_app_database():
    """Create and migrate the SQLite schema before serving API requests."""
    database.initialize_database()


# ============================================================
# CORS CONFIGURATION
# ============================================================

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CIVICTRUST_ALLOWED_ORIGINS",
        "http://localhost:5173,http://localhost:5175,http://127.0.0.1:5173,http://127.0.0.1:5175",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# SERVE UPLOADED IMAGES
# ============================================================

app.mount(
    "/uploads",
    StaticFiles(directory=str(UPLOADS_DIR)),
    name="uploads"
)


# ============================================================
# HOME AND HEALTH CHECK
# ============================================================

@app.get("/")
def home():
    index_file = Path("frontend/dist/index.html")
    if index_file.is_file():
        return FileResponse(index_file)
    return {
        "message": "Welcome to CivicTrust AI API",
        "status": "Running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


# ============================================================
# API ROUTERS
# ============================================================

app.include_router(classification_router)
app.include_router(auth_router)
app.include_router(officer_router)
app.include_router(complaints_router)
app.include_router(notifications_router)

# In production the frontend is built into this service so one public origin
# serves both the React app and its API. Keep API routes above this fallback.
FRONTEND_DIST = Path("frontend/dist")
if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
