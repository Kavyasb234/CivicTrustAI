from pathlib import Path
import shutil
import tempfile

from fastapi import APIRouter, UploadFile, File, HTTPException

from backend.services.classifier_service import predict_civic_issue

router = APIRouter(
    prefix="/api/classification",
    tags=["AI Classification"]
)


@router.post("/predict")
async def predict_image(file: UploadFile = File(...)):

    allowed_types = {
        "image/jpeg",
        "image/png",
        "image/webp"
    }

    print("UPLOAD CONTENT TYPE:", file.content_type)
    print("UPLOAD FILENAME:", file.filename)

    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Please upload a JPG, PNG or WEBP image."
        )

    suffix = Path(file.filename or "upload.jpg").suffix.lower()

    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise HTTPException(
            status_code=400,
            detail="Invalid image extension."
        )

    temporary_path = None

    try:
        with tempfile.NamedTemporaryFile(
            suffix=suffix,
            delete=False
        ) as temporary_file:

            temporary_path = Path(temporary_file.name)
            shutil.copyfileobj(file.file, temporary_file)

        result = predict_civic_issue(str(temporary_path))

        return result

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=(
                f"Classification failed: "
                f"{type(error).__name__}: {error}"
            )
        )

    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)

        await file.close()