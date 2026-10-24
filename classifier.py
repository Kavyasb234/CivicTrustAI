
from pathlib import Path


SUPPORTED_CATEGORIES = [
    "Pothole",
    "Garbage",
    "Drainage",
    "Water Leakage",
    "Other",
]


def classify_complaint(image_path: str) -> dict:
    """
    Classify a civic issue image.

    This is an interface placeholder, not a trained AI model.
    Replace it with a validated image-classification model.

    Returns:
        dict: Prediction information and review status.
    """
    path = Path(image_path)

    if not path.is_file():
        raise FileNotFoundError(
            f"Complaint image not found: {image_path}"
        )

    return {
        "predicted_category": None,
        "confidence": None,
        "needs_manual_review": True,
        "message": (
            "AI classification is not configured yet. "
            "Please select the category manually."
        ),
    }

