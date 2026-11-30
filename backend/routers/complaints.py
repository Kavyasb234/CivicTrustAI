from pathlib import Path
from uuid import uuid4
from io import BytesIO

from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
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

        # Verify that the file is actually an image
        try:
            image = Image.open(BytesIO(contents))
            image.verify()
        except (UnidentifiedImageError, OSError):
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is not a valid image."
            )

        # Save using a generated filename
        extension = ALLOWED_TYPES[file.content_type]
        filename = f"{uuid4().hex}{extension}"

        saved_image_path = UPLOAD_DIR / filename
        saved_image_path.write_bytes(contents)

        # Save complaint in SQLite, including map coordinates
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

        return {
            "success": True,
            "message": "Complaint submitted successfully.",
            "complaint_id": public_id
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
            detail=f"Complaint submission failed: {type(error).__name__}: {error}"
        )

    finally:
        await file.close()