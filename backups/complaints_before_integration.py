from pathlib import Path
from uuid import uuid4
from io import BytesIO

from fastapi import (
    APIRouter,
    Depends,
    UploadFile,
    File,
    Form,
    HTTPException,
    Query
)

from authenticity_detection.predict import analyze_image
from PIL import Image, UnidentifiedImageError

import database
from backend.auth import get_current_user


router = APIRouter(
    prefix="/api/complaints",
    tags=["Citizen Complaints"]
)


UPLOAD_DIR = Path("uploads/complaints")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp"
}

MAX_FILE_SIZE = 5 * 1024 * 1024


# ============================================================
# COMMON CITIZEN VALIDATION
# ============================================================

def require_citizen(current_user: dict):

    if current_user.get("role") != "citizen":
        raise HTTPException(
            status_code=403,
            detail="Citizen access required."
        )


# ============================================================
# 1. SUBMIT COMPLAINT
# ============================================================

@router.post("/submit")
async def submit_complaint(
    category: str = Form(...),
    description: str = Form(...),
    location: str = Form(...),
    visibility: str = Form("Private"),
    latitude: float | None = Form(None),
    longitude: float | None = Form(None),
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):

    require_citizen(current_user)

    allowed_categories = {
        "Pothole",
        "Garbage",
        "Drainage",
        "Water Leakage",
        "Other"
    }

    if category not in allowed_categories:
        raise HTTPException(
            status_code=400,
            detail="Invalid complaint category."
        )

    if visibility not in {"Private", "Public"}:
        raise HTTPException(
            status_code=400,
            detail="Visibility must be Private or Public."
        )

    if not description.strip() or not location.strip():
        raise HTTPException(
            status_code=400,
            detail="Description and location are required."
        )

    if (latitude is None) != (longitude is None):
        raise HTTPException(
            status_code=400,
            detail="Both latitude and longitude must be provided together."
        )

    if latitude is not None and not -90 <= latitude <= 90:
        raise HTTPException(
            status_code=400,
            detail="Invalid latitude."
        )

    if longitude is not None and not -180 <= longitude <= 180:
        raise HTTPException(
            status_code=400,
            detail="Invalid longitude."
        )

    saved_image_path = None

    try:

        if file.content_type not in ALLOWED_TYPES:
            raise HTTPException(
                status_code=400,
                detail="Upload a JPG, PNG or WEBP image."
            )

        contents = await file.read(MAX_FILE_SIZE + 1)

        if not contents:
            raise HTTPException(
                status_code=400,
                detail="Uploaded image is empty."
            )

        if len(contents) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=400,
                detail="Image must be smaller than 5 MB."
            )

        try:

            image = Image.open(BytesIO(contents))
            image.verify()

        except (UnidentifiedImageError, OSError):

            raise HTTPException(
                status_code=400,
                detail="The uploaded file is not a valid image."
            )

        extension = ALLOWED_TYPES[file.content_type]

        filename = f"{uuid4().hex}{extension}"

        saved_image_path = UPLOAD_DIR / filename

        saved_image_path.write_bytes(contents)

        # AI image authenticity analysis
        authenticity_result = analyze_image(
            str(saved_image_path)
        )

        # Save complaint
        public_id = database.save_complaint(
            citizen_name=current_user["name"],
            category=category,
            description=description.strip(),
            location=location.strip(),
            image_path=str(saved_image_path),
            user_id=current_user["id"],
            visibility=visibility,
            latitude=latitude,
            longitude=longitude
        )

        # Save authenticity result
        database.save_image_authenticity(
            complaint_ref=public_id,
            image_role="citizen_complaint",
            image_path=str(saved_image_path),
            result=authenticity_result
        )

        return {
            "success": True,
            "message": "Complaint submitted successfully.",
            "complaint_id": public_id,
            "authenticity": {
                "verdict": authenticity_result.get("verdict"),
                "confidence": authenticity_result.get("confidence"),
                "needs_manual_review": authenticity_result.get(
                    "needs_manual_review"
                )
            }
        }

    except HTTPException:

        if saved_image_path and saved_image_path.exists():
            saved_image_path.unlink()

        raise

    except Exception as error:

        if saved_image_path and saved_image_path.exists():
            saved_image_path.unlink()

        raise HTTPException(
            status_code=500,
            detail=(
                f"Complaint submission failed: "
                f"{type(error).__name__}: {error}"
            )
        )

    finally:

        await file.close()


# ============================================================
# 2. GET LOGGED-IN CITIZEN'S COMPLAINT HISTORY
# ============================================================

@router.get("/my")
def get_my_complaints(
    current_user: dict = Depends(get_current_user)
):

    require_citizen(current_user)

    complaints = database.get_user_complaints(
        current_user["id"]
    )

    return {
        "success": True,
        "count": len(complaints),
        "complaints": complaints
    }


# ============================================================
# 3. PUBLIC COMMUNITY FEED
# NEWEST OR MOST SUPPORTED
# ============================================================

@router.get("/community-feed")
def get_community_feed(
    sort: str = Query(
        "latest",
        pattern="^(latest|supported)$"
    ),
    current_user: dict = Depends(get_current_user)
):

    require_citizen(current_user)

    if sort == "supported":

        order_clause = (
            "support_count DESC, "
            "c.created_at DESC, "
            "c.id DESC"
        )

    else:

        order_clause = (
            "c.created_at DESC, "
            "c.id DESC"
        )

    query = f"""
        SELECT
            c.id,
            c.public_id,
            c.category,
            c.description,
            c.location,
            c.image_path,
            c.status,
            c.created_at,
            c.priority_score,
            c.severity_score,

            (
                SELECT COUNT(*)
                FROM supports s
                WHERE s.complaint_id = c.id
            ) AS support_count,

            (
                SELECT COUNT(*)
                FROM comments cm
                WHERE cm.complaint_id = c.id
            ) AS comment_count

        FROM complaints c

        WHERE c.visibility = 'Public'

        ORDER BY {order_clause}
    """

    with database.get_connection() as connection:

        rows = connection.execute(query).fetchall()

    complaints = [
        dict(row)
        for row in rows
    ]

    return {
        "success": True,
        "mode": sort,
        "count": len(complaints),
        "complaints": complaints
    }


# ============================================================
# 4. NEARBY PUBLIC COMPLAINTS
# ONLY AFTER LOCATION PERMISSION
# ============================================================

@router.get("/nearby")
def get_nearby_complaints(
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
    radius_km: float = Query(3, gt=0, le=50),
    current_user: dict = Depends(get_current_user)
):

    require_citizen(current_user)

    complaints = database.get_nearby_public_complaints(
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km
    )

    # Add community support and comment counts
    for complaint in complaints:

        complaint["support_count"] = database.get_support_count(
            complaint["id"]
        )

        complaint["comment_count"] = len(
            database.get_comments(complaint["id"])
        )

    return {
        "success": True,
        "mode": "nearest",
        "radius_km": radius_km,
        "count": len(complaints),
        "complaints": complaints
    }


# ============================================================
# 5. GET INDIVIDUAL COMPLAINT BY PUBLIC ID
# ============================================================

@router.get("/{complaint_id}")
def get_complaint(
    complaint_id: str,
    current_user: dict = Depends(get_current_user)
):

    require_citizen(current_user)

    complaint = database.get_complaint_by_public_id(
        complaint_id
    )

    if not complaint:

        raise HTTPException(
            status_code=404,
            detail="Complaint not found."
        )

    if complaint["user_id"] != current_user["id"]:

        raise HTTPException(
            status_code=403,
            detail="You cannot access this complaint."
        )

    return {
        "success": True,
        "complaint": complaint
    }