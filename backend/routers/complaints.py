
from pathlib import Path
from uuid import uuid4
from io import BytesIO

from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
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

MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB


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
    # Only citizens can submit complaints
    if current_user.get("role") != "citizen":
        raise HTTPException(
            status_code=403,
            detail="Only citizens can submit complaints."
        )

    # Validate category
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

    # Validate visibility
    if visibility not in {"Private", "Public"}:
        raise HTTPException(
            status_code=400,
            detail="Visibility must be Private or Public."
        )

    # Validate required text
    if not description.strip() or not location.strip():
        raise HTTPException(
            status_code=400,
            detail="Description and location are required."
        )

    # Latitude and longitude must be supplied together
    if (latitude is None) != (longitude is None):
        raise HTTPException(
            status_code=400,
            detail="Both latitude and longitude must be provided together."
        )

    # Validate coordinate ranges
    if latitude is not None and not -90 <= latitude <= 90:
        raise HTTPException(
            status_code=400,
            detail="Latitude must be between -90 and 90."
        )

    if longitude is not None and not -180 <= longitude <= 180:
        raise HTTPException(
            status_code=400,
            detail="Longitude must be between -180 and 180."
        )

    saved_image_path = None

    try:
        # Validate image content type
        if file.content_type not in ALLOWED_TYPES:
            raise HTTPException(
                status_code=400,
                detail="Upload a JPG, PNG or WEBP image."
            )

        # Read image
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

        # Verify actual image content
        try:
            image = Image.open(BytesIO(contents))
            image.verify()

        except (UnidentifiedImageError, OSError):
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is not a valid image."
            )

        # Generate unique filename
        extension = ALLOWED_TYPES[file.content_type]
        filename = f"{uuid4().hex}{extension}"

        saved_image_path = UPLOAD_DIR / filename

        # Save uploaded image
        saved_image_path.write_bytes(contents)

        # STEP 1: Analyze image authenticity
        authenticity_result = analyze_image(
            str(saved_image_path)
        )

        # STEP 2: Save complaint in SQLite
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

        # STEP 3: Save authenticity result in SQLite
        database.save_image_authenticity(
            complaint_ref=public_id,
            image_role="citizen_complaint",
            image_path=str(saved_image_path),
            result=authenticity_result
        )

        # STEP 4: Return successful response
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


@router.get("/{complaint_id}")
def get_complaint(
    complaint_id: str,
    current_user: dict = Depends(get_current_user)
):
    # Only citizens can access this endpoint
    if current_user.get("role") != "citizen":
        raise HTTPException(
            status_code=403,
            detail="Citizen access required."
        )

    # Fetch complaint
    complaint = database.get_complaint_by_public_id(
        complaint_id
    )

    if not complaint:
        raise HTTPException(
            status_code=404,
            detail="Complaint not found."
        )

    # Check complaint ownership
    if complaint["user_id"] != current_user["id"]:
        raise HTTPException(
            status_code=403,
            detail="You cannot access this complaint."
        )

    return {
        "success": True,
        "complaint": complaint
    }
