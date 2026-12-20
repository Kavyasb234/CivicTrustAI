import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr
from jose import jwt, JWTError
from sqlite3 import IntegrityError

# Make the project root accessible
BASE_DIR = Path(__file__).resolve().parents[1]

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import database


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"]
)

# Configure JWT
SECRET_KEY = os.getenv("CIVICTRUST_SECRET_KEY")

if not SECRET_KEY and os.getenv("CIVICTRUST_ENV", "development").lower() == "production":
    raise RuntimeError("CIVICTRUST_SECRET_KEY must be set in production.")

if not SECRET_KEY:
    SECRET_KEY = "CHANGE-THIS-LOCAL-DEV-SECRET-BEFORE-DEPLOYMENT"

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

security = HTTPBearer()


# -----------------------------
# REQUEST MODELS
# -----------------------------

class CitizenRegister(BaseModel):
    name: str
    email: EmailStr
    password: str
    phone: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


# -----------------------------
# JWT TOKEN GENERATION
# -----------------------------

def create_access_token(user):

    expires = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user["id"]),
        "role": user["role"],
        "email": user["email"],
        "exp": expires
    }

    return jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )


# -----------------------------
# CITIZEN REGISTRATION
# -----------------------------

@router.post("/register")
def register_citizen(data: CitizenRegister):

    try:
        user_id = database.register_citizen(
            name=data.name,
            email=str(data.email),
            password=data.password,
            phone=data.phone
        )

        return {
            "success": True,
            "message": "Citizen registered successfully.",
            "user_id": user_id
        }

    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Email already registered."
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


# -----------------------------
# CITIZEN LOGIN
# -----------------------------

@router.post("/citizen/login")
def citizen_login(data: LoginRequest):

    user = database.authenticate_citizen(
        email=str(data.email),
        password=data.password
    )

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    token = create_access_token(user)

    return {
        "success": True,
        "message": "Citizen login successful.",
        "access_token": token,
        "token_type": "bearer",
        "user": user
    }


# -----------------------------
# OFFICER LOGIN
# -----------------------------

@router.post("/officer/login")
def officer_login(data: LoginRequest):

    officer = database.authenticate_officer(
        email=str(data.email),
        password=data.password
    )

    if not officer:
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials or inactive officer account."
        )

    token = create_access_token(officer)

    return {
        "success": True,
        "message": "Officer login successful.",
        "access_token": token,
        "token_type": "bearer",
        "user": officer
    }


# -----------------------------
# AUTHENTICATION DEPENDENCY
# -----------------------------

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):

    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = int(payload.get("sub"))
        role = payload.get("role")

        if role not in ("citizen", "officer"):
            raise HTTPException(
                status_code=401,
                detail="Invalid user role."
            )

    except (JWTError, ValueError, TypeError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token."
        )

    if role == "citizen":
        user = database.get_citizen_by_id(user_id)

    else:
        user = database.get_officer_by_id(user_id)

        if user and not user.get("active", 1):
            raise HTTPException(
                status_code=403,
                detail="Officer account is inactive."
            )

    if not user:
        raise HTTPException(
            status_code=401,
            detail="User account not found."
        )

    return {
        **user,
        "role": role
    }


# -----------------------------
# CURRENT USER PROFILE
# -----------------------------

@router.get("/me")
def get_my_profile(
    current_user: dict = Depends(get_current_user)
):

    return {
        "success": True,
        "user": current_user
    }
