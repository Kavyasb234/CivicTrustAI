from pathlib import Path
from uuid import uuid4
from io import BytesIO
import tempfile
import logging

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    UploadFile,
    File,
    Form
)
from pydantic import BaseModel
from PIL import Image, UnidentifiedImageError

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


@router.post("/verify-resolution")
async def verify_resolution_image(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "officer":
        raise HTTPException(403, "Officer access required.")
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
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=ALLOWED_TYPES[file.content_type], delete=False) as temp_file:
            temp_file.write(contents)
            temp_path = Path(temp_file.name)
        result = analyze_image(str(temp_path))
        return {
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
# REQUEST MODEL
# ============================================================

class TakeResponsibilityRequest(BaseModel):
    authority: str


# ============================================================
# 1. OFFICER DASHBOARD
# ============================================================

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
            "authority_type": current_user.get("authority_type"),
            "department": current_user.get("department") or "General Civic Department",
            "designation": current_user["designation"],
            "jurisdiction": current_user["jurisdiction"]
        },
        "stats": database.get_officer_dashboard_stats(officer_id),
        "complaints": database.get_officer_complaints(officer_id)
    }


# ============================================================
# 2. TAKE RESPONSIBILITY FOR A COMPLAINT
# ============================================================

@router.post("/complaints/{complaint_id}/take")
def take_responsibility(
    complaint_id: int,
    request: TakeResponsibilityRequest,
    current_user: dict = Depends(get_current_user)
):
    if current_user.get("role") != "officer":
        raise HTTPException(403, "Officer access required.")

    try:
        database.take_complaint_responsibility(
            complaint_id=complaint_id,
            officer_id=current_user["id"],
            authority=request.authority
        )

        with database.get_connection() as connection:
            complaint = connection.execute(
                "SELECT user_id, category FROM complaints WHERE id = ?",
                (complaint_id,)
            ).fetchone()
        if complaint and complaint["user_id"]:
            try:
                database.create_notification(
                    complaint["user_id"], "citizen",
                    f"An officer reviewed your {complaint['category']} complaint and accepted it for handling.",
                    complaint_id, "officer_review"
                )
            except Exception:
                logging.exception("Complaint assigned, but citizen notification could not be created.")

        return {
            "success": True,
            "message": (
                "You have successfully taken responsibility "
                "for this complaint."
            )
        }

    except PermissionError as error:
        raise HTTPException(403, str(error))

    except ValueError as error:
        raise HTTPException(400, str(error))


# ============================================================
# 3. UPLOAD RESOLUTION EVIDENCE
# ============================================================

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
        if not details.strip():
            raise HTTPException(400, "Enter the resolution details before uploading.")

        # Keep resolution entry inside this officer's complaint category.
        with database.get_connection() as connection:
            complaint = connection.execute(
                """SELECT c.*, o.department AS officer_department
                   FROM complaints c
                   JOIN officers o ON o.id = ? AND o.active = 1
                   WHERE c.id = ?""",
                (current_user["id"], complaint_id)
            ).fetchone()

        if not complaint:
            raise HTTPException(404, "Complaint not found.")
        if database.normalize_department_name(complaint["assigned_department"]) != database.normalize_department_name(complaint["officer_department"]):
            raise HTTPException(403, "This complaint is outside your department category.")
        if complaint["status"] in ("Awaiting Citizen Confirmation", "Resolved", "Rejected"):
            raise HTTPException(400, "This complaint already has a resolution awaiting citizen review or is closed.")
        if not complaint["image_path"]:
            raise HTTPException(400, "Original complaint image not found.")

        # Validate file type
        if file.content_type not in ALLOWED_TYPES:
            raise HTTPException(
                400,
                "Upload JPG, PNG or WEBP."
            )

        # Read and validate file size
        contents = await file.read(MAX_FILE_SIZE + 1)

        if not contents or len(contents) > MAX_FILE_SIZE:
            raise HTTPException(
                400,
                "Image must be between 1 byte and 5 MB."
            )

        # Validate image
        try:
            image = Image.open(BytesIO(contents))
            image.verify()

        except (UnidentifiedImageError, OSError):
            raise HTTPException(400, "Invalid image.")

        # Save resolution image
        filename = (
            f"{uuid4().hex}"
            f"{ALLOWED_TYPES[file.content_type]}"
        )

        saved_path = UPLOAD_DIR / filename
        saved_path.write_bytes(contents)

        # ----------------------------------------------------
        # IMAGE AUTHENTICITY ANALYSIS
        # ----------------------------------------------------

        authenticity_result = analyze_image(str(saved_path))

        # ----------------------------------------------------
        # COMPARE ORIGINAL AND RESOLUTION IMAGES
        # ----------------------------------------------------

        comparison_results = database.compare_resolution_images(
            complaint["image_path"],
            str(saved_path)
        )

        comparison_results = {
            "comparison": comparison_results,
            "authenticity": authenticity_result
        }

        # ----------------------------------------------------
        # SUBMIT RESOLUTION FOR CITIZEN CONFIRMATION
        # ----------------------------------------------------

        database.submit_resolution_for_confirmation(
            complaint_id=complaint_id,
            officer_id=current_user["id"],
            image_path=str(saved_path),
            comparison_results=comparison_results,
            resolution_details=details.strip()
        )

        # Secondary records must not turn an already-saved resolution into a
        # failed upload (or cause the saved evidence file to be removed).
        try:
            with database.get_connection() as connection:
                complaint_owner = connection.execute(
                    "SELECT user_id, category FROM complaints WHERE id = ?",
                    (complaint_id,)
                ).fetchone()
            if complaint_owner and complaint_owner["user_id"]:
                database.create_notification(
                    complaint_owner["user_id"], "citizen",
                    f"An officer submitted a resolution for your {complaint_owner['category']} complaint. Please review it.",
                    complaint_id, "resolution_review"
                )
        except Exception:
            logging.exception("Resolution saved, but citizen notification could not be created.")

        try:
            database.save_image_authenticity(
                complaint_ref=complaint_id,
                image_role="officer_resolution",
                image_path=saved_path,
                result=authenticity_result
            )
        except Exception:
            logging.exception("Resolution saved, but authenticity metadata could not be recorded.")

        return {
            "success": True,
            "message": (
                "Resolution submitted for citizen confirmation."
            ),
            "authenticity": {
                "verdict": authenticity_result.get("verdict"),
                "confidence": authenticity_result.get("confidence"),
                "needs_manual_review": authenticity_result.get(
                    "needs_manual_review"
                ),
                "reasons": authenticity_result.get("reasons", [])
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
        raise HTTPException(
            500,
            f"Resolution upload failed: {error}"
        )

    finally:
        await file.close()
