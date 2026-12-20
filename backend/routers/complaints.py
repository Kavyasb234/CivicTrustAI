from pathlib import Path
from uuid import uuid4
import tempfile
import hashlib
import time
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
AUTHENTICITY_CACHE = {}


@router.post("/verify-image")
async def verify_complaint_image(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    require_citizen(current_user)
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(400, "Upload a JPG, PNG or WEBP image.")
    contents = await file.read(MAX_FILE_SIZE + 1)
    if not contents or len(contents) > MAX_FILE_SIZE:
        raise HTTPException(400, "Image must be between 1 byte and 5 MB.")
    try:
        image = Image.open(BytesIO(contents))
        image.verify()
    except (UnidentifiedImageError, OSError):
        raise HTTPException(400, "The uploaded file is not a valid image.")
    suffix = ALLOWED_TYPES[file.content_type]
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp_file:
            temp_file.write(contents)
            temp_path = Path(temp_file.name)
        result = analyze_image(str(temp_path))
        digest = hashlib.sha256(contents).hexdigest()
        AUTHENTICITY_CACHE[digest] = (time.time(), result)
        if len(AUTHENTICITY_CACHE) > 200:
            oldest = sorted(AUTHENTICITY_CACHE, key=lambda key: AUTHENTICITY_CACHE[key][0])[:50]
            for key in oldest:
                AUTHENTICITY_CACHE.pop(key, None)
        return {
            "verified": result.get("verdict") == "Likely Genuine",
            "allow_submission": result.get("verdict") not in {
                "Likely AI-Generated", "Possible Manipulation"
            },
            "verdict": result.get("verdict"),
            "confidence": result.get("confidence"),
            "reasons": result.get("reasons", []),
            "needs_manual_review": result.get("needs_manual_review", False),
        }
    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink()
        await file.close()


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
    if " ".join(location.casefold().split()) in {
        "location not shared (gps unavailable)",
        "location unavailable",
        "unknown location",
    }:
        raise HTTPException(400, "Choose a complaint location before submitting.")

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

        # Final server-side image authenticity gate; the browser check is not trusted.
        digest = hashlib.sha256(contents).hexdigest()
        duplicate = database.find_exact_duplicate_complaint(
            current_user["id"], category, description, location, digest
        )
        if duplicate:
            raise HTTPException(
                status_code=409,
                detail=f"This complaint was already submitted as {duplicate['public_id']}. Open that complaint instead of submitting it again."
            )
        cached = AUTHENTICITY_CACHE.get(digest)
        if cached and time.time() - cached[0] < 1800:
            authenticity_result = cached[1]
        else:
            authenticity_result = analyze_image(str(saved_image_path))
        if authenticity_result.get("verdict") in {"Likely AI-Generated", "Possible Manipulation"}:
            reasons = " ".join(authenticity_result.get("reasons", []))
            raise HTTPException(
                status_code=400,
                detail=f"Image could not be verified as an original photo ({authenticity_result.get('verdict')}). {reasons} Please upload another image."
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
        saved_complaint = database.get_complaint_by_public_id(public_id)
        database.create_notification(
            current_user["id"], "citizen",
            f"Your {category} complaint was submitted and is awaiting officer review.",
            complaint_id=saved_complaint["id"],
            kind="complaint_submitted"
        )
        with database.get_connection() as connection:
            officers = connection.execute(
                """SELECT id FROM officers
                   WHERE CASE WHEN TRIM(COALESCE(department, '')) = ''
                       THEN 'general civic department'
                       ELSE REPLACE(LOWER(TRIM(department)), 'general civil department', 'general civic department')
                   END = ?
                   AND active = 1""",
                (database.normalize_department_name(saved_complaint.get("assigned_department")),)
            ).fetchall() if saved_complaint.get("assigned_department") else []
        for officer in officers:
            database.create_notification(
                officer["id"], "officer",
                f"A new {category} complaint is waiting for department review.",
                saved_complaint["id"], "new_complaint"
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
def get_my_complaints(current_user: dict = Depends(get_current_user)):
    require_citizen(current_user)

    complaints = database.get_user_complaints(current_user["id"])

    for complaint in complaints:
        complaint["authenticity"] = database.get_image_authenticity(
            complaint.get("public_id"),
            image_role="citizen_complaint"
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
            ) AS comment_count,

            EXISTS (
                SELECT 1 FROM supports s
                WHERE s.complaint_id = c.id AND s.user_id = :user_id
            ) AS supported_by_me

        FROM complaints c

        WHERE c.visibility = 'Public'

        ORDER BY {order_clause}
    """

    with database.get_connection() as connection:

        rows = connection.execute(query, {"user_id": current_user["id"]}).fetchall()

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
        complaint["supported_by_me"] = database.user_has_supported(
            complaint["id"], current_user["id"]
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

@router.post("/{complaint_id}/support")
def support_complaint(complaint_id: int, current_user: dict = Depends(get_current_user)):
    require_citizen(current_user)
    with database.get_connection() as connection:
        before = connection.execute("SELECT visibility FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if not before:
        raise HTTPException(404, "Complaint not found.")
    try:
        added = database.toggle_support(complaint_id, current_user["id"])
    except ValueError as error:
        raise HTTPException(400, str(error))
    with database.get_connection() as connection:
        row = connection.execute("SELECT user_id, assigned_officer_id, category FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if added and row:
        if current_user["role"] == "officer" or row["user_id"] != current_user["id"]:
            database.create_notification(row["user_id"], "citizen", f"Someone supported your {row['category']} complaint.", complaint_id, "support")
        if row["assigned_officer_id"] and (current_user["role"] == "citizen" or row["assigned_officer_id"] != current_user["id"]):
            database.create_notification(row["assigned_officer_id"], "officer", f"A citizen supported a {row['category']} complaint in your department.", complaint_id, "support")
    return {"success": True, "supported": added, "count": database.get_support_count(complaint_id)}


@router.post("/{complaint_id}/resolution-review")
def review_resolution(complaint_id: int, payload: dict, current_user: dict = Depends(get_current_user)):
    require_citizen(current_user)
    resolved = payload.get("is_resolved")
    reason = payload.get("reason")
    try:
        database.confirm_complaint_resolution(complaint_id, current_user["id"], resolved, reason)
    except PermissionError as error:
        raise HTTPException(403, str(error))
    except ValueError as error:
        raise HTTPException(400, str(error))
    with database.get_connection() as connection:
        row = connection.execute("SELECT assigned_officer_id, category FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if row and row["assigned_officer_id"]:
        message = f"A citizen confirmed the resolution of a {row['category']} complaint." if resolved else f"A citizen reviewed a {row['category']} complaint and requested more work: {reason}"
        database.create_notification(row["assigned_officer_id"], "officer", message, complaint_id, "citizen_review")
    return {"success": True, "message": "Your review has been sent to the officer."}


@router.get("/{complaint_id}/comments")
def complaint_comments(complaint_id: int, current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in {"citizen", "officer"}:
        raise HTTPException(403, "User access required.")
    with database.get_connection() as connection:
        row = connection.execute("SELECT visibility, assigned_department FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
        officer = connection.execute("SELECT department FROM officers WHERE id = ?", (current_user["id"],)).fetchone() if current_user["role"] == "officer" else None
    if not row:
        raise HTTPException(404, "Complaint not found.")
    if row["visibility"] != "Public" and current_user["role"] != "officer":
        raise HTTPException(403, "Comments are available for public complaints only.")
    if current_user["role"] == "officer" and (not officer or database.normalize_department_name(officer["department"]) != database.normalize_department_name(row["assigned_department"])):
        raise HTTPException(403, "This complaint is outside your department category.")
    return {"comments": database.get_comments(complaint_id)}


@router.post("/{complaint_id}/comments")
def add_complaint_comment(complaint_id: int, payload: dict, current_user: dict = Depends(get_current_user)):
    require_citizen(current_user)
    message = str(payload.get("message", "")).strip()
    try:
        comment_id = database.add_comment(complaint_id, current_user["id"], message)
    except ValueError as error:
        raise HTTPException(400, str(error))
    with database.get_connection() as connection:
        row = connection.execute("SELECT user_id, assigned_officer_id, category FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if row:
        if row["user_id"] != current_user["id"]:
            database.create_notification(row["user_id"], "citizen", f"Someone commented on your {row['category']} complaint.", complaint_id, "comment")
        if row["assigned_officer_id"]:
            database.create_notification(row["assigned_officer_id"], "officer", f"A citizen commented on a {row['category']} complaint in your department.", complaint_id, "comment")
    return {"success": True, "comment_id": comment_id, "comments": database.get_comments(complaint_id)}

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
