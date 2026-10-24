
from pathlib import Path
from typing import Any

# Supported civic issue categories
SUPPORTED_CATEGORIES = [
    "Pothole",
    "Garbage",
    "Drainage",
    "Water Leakage",
    "Other",
]


def validate_image(image_path: str) -> bool:
    """
    Check whether the given image exists and can be opened.

    Args:
        image_path: Path to the uploaded image.

    Returns:
        True if the image is valid.

    Raises:
        FileNotFoundError: If the image does not exist.
        ValueError: If the file is not a supported or valid image.
    """
    path = Path(image_path)

    if not path.is_file():
        raise FileNotFoundError(
            f"Complaint image not found: {image_path}"
        )

    try:
        from PIL import Image, UnidentifiedImageError

        with Image.open(path) as image:
            image.verify()

    except (UnidentifiedImageError, OSError, ValueError) as error:
        raise ValueError(
            "The uploaded file is not a valid image."
        ) from error

    return True


def classify_complaint(
    image_path: str,
    selected_category: str | None = None,
) -> dict[str, Any]:
    """
    Validate a civic issue image and prepare classification information.

    IMPORTANT:
    This function does not contain a trained AI model.
    It therefore does not generate predictions or confidence scores.

    Args:
        image_path: Path to the complaint image.
        selected_category: Category selected by the citizen, if available.

    Returns:
        Dictionary containing validation and review information.
    """
    validate_image(image_path)

    if (
        selected_category is not None
        and selected_category not in SUPPORTED_CATEGORIES
    ):
        raise ValueError(
            f"Unsupported category: {selected_category}"
        )

    return {
        "predicted_category": None,
        "selected_category": selected_category,
        "confidence": None,
        "image_valid": True,
        "needs_manual_review": True,
        "model_available": False,
        "message": (
            "Image validated successfully. "
            "AI classification is not configured yet. "
            "Please select or confirm the complaint category manually."
        ),
    }


if __name__ == "__main__":
    print("CivicTrust AI classifier module")
    print("Supported categories:")

    for category in SUPPORTED_CATEGORIES:
        print(f"- {category}")

    print("\nNo trained AI model is connected yet.")

