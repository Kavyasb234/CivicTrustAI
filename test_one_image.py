
from pathlib import Path

from test_combined_models import (
    POTHOLE_MODEL_PATH,
    WASTE_MODEL_PATH,
    load_mobilenet,
    predict_image,
)

ROOT = Path(__file__).resolve().parent

# Change this path to an actual test image.
IMAGE_PATH = (
    ROOT
    / "datasets"
    / "pothole-detection"
    / "test"
    / "pothole"
)

# Automatically choose the first image in the folder.
image_files = [
    path
    for path in IMAGE_PATH.iterdir()
    if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
]

if not image_files:
    raise FileNotFoundError(
        f"No images found in {IMAGE_PATH}"
    )

image_path = image_files[0]

pothole_model, pothole_classes = load_mobilenet(
    POTHOLE_MODEL_PATH,
    "state_dict",
)

waste_model, waste_classes = load_mobilenet(
    WASTE_MODEL_PATH,
    "model_state_dict",
)

print(f"\nTest image: {image_path.name}")

pothole_result = predict_image(
    pothole_model,
    pothole_classes,
    image_path,
)

waste_result = predict_image(
    waste_model,
    waste_classes,
    image_path,
)

print("\nPOTHOLE MODEL")
print("Prediction:", pothole_result["label"])
print(f"Confidence: {pothole_result['confidence']:.2%}")

print("\nWASTE MODEL")
print("Prediction:", waste_result["label"])
print(f"Confidence: {waste_result['confidence']:.2%}")

print(
    "\nNote: These are separate model predictions, "
    "not a combined five-category classification."
)

