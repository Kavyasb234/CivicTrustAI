from pathlib import Path
from uuid import uuid4

from fastapi import (
    APIRouter, Depends, HTTPException,
    UploadFile, File, Form
)
from PIL import Image, UnidentifiedImageError
from io import BytesIO

import database
from backend.auth import get_current_user
from authenticity_detection.predict import analyze_image


router = APIRouter(
    prefix="/api/officer",
    tags=["Officer Dashboard"]
)

UPLOAD_DIR = Path("uploads/resolutions")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp"
}

MAX_FILE_SIZE = 5 * 1024 * 1024


@router.get("/dashboard")
def get_officer_dashboard(
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "officer":
        raise HTTPException(403, "Officer access required.")

    officer_id = current_user["id"]

    return {
        "success": True,
        "officer": {
            "id": officer_id,
            "name": current_user["name"],
            "email": current_user["email"],
            "department": current_user["department"],
            "designation": current_user["designation"],
            "jurisdiction": current_user["jurisdiction"]
        },
        "stats": database.get_officer_dashboard_stats(officer_id),
        "complaints": database.get_officer_complaints(officer_id)
    }


@router.post("/resolution/{complaint_id}")
async def upload_resolution(
    complaint_id: int,
    details: str = Form(...),
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "officer":
        raise HTTPException(403, "Officer access required.")

    saved_path = None

    try:
        if file.content_type not in ALLOWED_TYPES:
            raise HTTPException(400, "Upload JPG, PNG or WEBP.")

        contents = await file.read(MAX_FILE_SIZE + 1)

        if not contents or len(contents) > MAX_FILE_SIZE:
            raise HTTPException(400, "Image must be between 1 byte and 5 MB.")

        try:
            image = Image.open(BytesIO(contents))
            image.verify()
        except (UnidentifiedImageError, OSError):
            raise HTTPException(400, "Invalid image.")

        filename = f"{uuid4().hex}{ALLOWED_TYPES[file.content_type]}"
        saved_path = UPLOAD_DIR / filename
        saved_path.write_bytes(contents)

        # Authenticity analysis
        authenticity_result = analyze_image(str(saved_path))

        # Compare original complaint image with resolution image
        with database.get_connection() as connection:
            complaint = connection.execute(
                "SELECT * FROM complaints WHERE id = ?",
                (complaint_id,)
            ).fetchone()

        if not complaint:
            raise HTTPException(404, "Complaint not found.")

        if not complaint["image_path"]:
            raise HTTPException(400, "Original complaint image not found.")

        comparison_results = database.compare_resolution_images(
            complaint["image_path"],
            str(saved_path)
        )

        comparison_results = {
            "comparison": comparison_results,
            "authenticity": authenticity_result
        }

        # Existing database workflow checks officer assignment,
        # department, authority and jurisdiction.
        database.submit_resolution_for_confirmation(
            complaint_id=complaint_id,
            officer_id=current_user["id"],
            image_path=str(saved_path),
            comparison_results=comparison_results
        )

        database.save_image_authenticity(
            complaint_ref=complaint_id,
            image_role="officer_resolution",
            image_path=saved_path,
            result=authenticity_result
        )

        return {
            "success": True,
            "message": "Resolution submitted for citizen confirmation.",
            "authenticity": {
                "verdict": authenticity_result.get("verdict"),
                "confidence": authenticity_result.get("confidence"),
                "needs_manual_review": authenticity_result.get(
                    "needs_manual_review"
                )
            },
            "comparison": comparison_results["comparison"]
        }

    except HTTPException:
        if saved_path and saved_path.exists():
            saved_path.unlink()
        raise

    except PermissionError as error:
        if saved_path and saved_path.exists():
            saved_path.unlink()
        raise HTTPException(403, str(error))

    except ValueError as error:
        if saved_path and saved_path.exists():
            saved_path.unlink()
        raise HTTPException(400, str(error))

    except Exception as error:
        if saved_path and saved_path.exists():
            saved_path.unlink()
        raise HTTPException(500, f"Resolution upload failed: {error}")

    finally:
        await file.close()