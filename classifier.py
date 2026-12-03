"""
CivicTrust AI - Multi-Model Complaint Classifier

Models:
1. MobileNetV3 - Pothole
2. MobileNetV3 - Garbage
3. YOLOv8 - Drainage

Confidence:
>= 80% : Automatic classification
50-79% : Citizen confirmation
< 50%  : Manual classification
"""

from pathlib import Path
from typing import Any
from water_leakage_classifier import predict_water_leakage_image
import sys

import torch
import torch.nn as nn
from PIL import Image, UnidentifiedImageError
from torchvision import models, transforms


# ==================================================
# PROJECT CONFIGURATION
# ==================================================

SUPPORTED_CATEGORIES = [
    "Pothole",
    "Garbage",
    "Drainage",
    "Water Leakage",
    "Other"
]

BASE_DIR = Path(__file__).resolve().parent

POTHOLE_MODEL_PATH = (
    BASE_DIR / "models" / "pothole_classifier_v2.pth"
)

WASTE_MODEL_PATH = (
    BASE_DIR / "models" / "waste_classifier.pth"
)

DRAINAGE_MODEL_PATH = (
    BASE_DIR / "runs" / "drainage_model" / "weights" / "best.pt"
)

DEVICE = torch.device(
    "cuda" if torch.cuda.is_available() else "cpu"
)

IMAGE_TRANSFORM = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        [0.485, 0.456, 0.406],
        [0.229, 0.224, 0.225]
    ),
])


# ==================================================
# MODEL CACHE
# ==================================================

_pothole_cache = None
_waste_cache = None
_drainage_cache = None


# ==================================================
# IMAGE VALIDATION
# ==================================================

def validate_image(image_path: str) -> bool:

    path = Path(image_path)

    if not path.is_file():
        raise FileNotFoundError(
            f"Complaint image not found: {image_path}"
        )

    try:
        with Image.open(path) as image:
            image.verify()

    except (
        UnidentifiedImageError,
        OSError,
        ValueError
    ) as error:

        raise ValueError(
            "The uploaded file is not a valid image."
        ) from error

    return True


# ==================================================
# CHECKPOINT LOADING
# ==================================================

def load_checkpoint(path: Path):

    if not path.is_file():
        raise FileNotFoundError(
            f"Model file not found: {path}"
        )

    try:
        return torch.load(
            path,
            map_location=DEVICE,
            weights_only=False
        )

    except TypeError:
        return torch.load(
            path,
            map_location=DEVICE
        )


def extract_state_dict(checkpoint):

    if isinstance(checkpoint, dict):

        for key in (
            "state_dict",
            "model_state_dict"
        ):

            if isinstance(checkpoint.get(key), dict):
                return checkpoint[key]

    return checkpoint


def clean_state_dict(state_dict):

    if not isinstance(state_dict, dict):
        raise ValueError(
            "Invalid model state dictionary."
        )

    cleaned = {}

    for key, value in state_dict.items():

        if key.startswith("module."):
            key = key[7:]

        cleaned[key] = value

    return cleaned


# ==================================================
# MOBILENET MODEL LOADING
# ==================================================

def load_mobilenet_model(
    model_path: Path,
    fallback_classes: list
):

    checkpoint = load_checkpoint(model_path)

    state_dict = clean_state_dict(
        extract_state_dict(checkpoint)
    )

    class_names = fallback_classes

    if (
        isinstance(checkpoint, dict)
        and checkpoint.get("class_names")
    ):

        class_names = list(
            checkpoint["class_names"]
        )

    model = models.mobilenet_v3_small(
        weights=None
    )

    model.classifier[3] = nn.Linear(
        model.classifier[3].in_features,
        len(class_names)
    )

    model.load_state_dict(state_dict)

    model.to(DEVICE)
    model.eval()

    return model, class_names


# ==================================================
# LOAD POTHOLE MODEL
# ==================================================

def load_pothole_model():

    global _pothole_cache

    if _pothole_cache is None:

        _pothole_cache = load_mobilenet_model(
            POTHOLE_MODEL_PATH,
            [
                "no pothole",
                "pothole"
            ]
        )

    return _pothole_cache


# ==================================================
# LOAD GARBAGE MODEL
# ==================================================

def load_waste_model():

    global _waste_cache

    if _waste_cache is None:

        _waste_cache = load_mobilenet_model(
            WASTE_MODEL_PATH,
            [
                "Cardboard",
                "Garbage",
                "Glass",
                "Metal",
                "Paper",
                "Plastic",
                "Trash"
            ]
        )

    return _waste_cache


# ==================================================
# LOAD DRAINAGE MODEL
# ==================================================

def load_drainage_model():

    global _drainage_cache

    if _drainage_cache is None:

        if not DRAINAGE_MODEL_PATH.is_file():

            raise FileNotFoundError(
                f"Drainage model not found: {DRAINAGE_MODEL_PATH}"
            )

        from ultralytics import YOLO

        _drainage_cache = YOLO(
            str(DRAINAGE_MODEL_PATH)
        )

    return _drainage_cache


# ==================================================
# MOBILENET PREDICTION
# ==================================================

def predict_mobilenet(
    image_path: str,
    model,
    class_names: list
) -> dict[str, Any]:

    with Image.open(image_path) as source:

        tensor = IMAGE_TRANSFORM(
            source.convert("RGB")
        ).unsqueeze(0).to(DEVICE)

    with torch.inference_mode():

        probabilities = torch.softmax(
            model(tensor),
            dim=1
        )[0]

    index = int(
        torch.argmax(probabilities).item()
    )

    return {
        "label": str(class_names[index]),
        "confidence": float(
            probabilities[index].item()
        )
    }


# ==================================================
# POTHOLE CLASSIFICATION
# ==================================================

def classify_pothole(image_path: str):

    model, class_names = load_pothole_model()

    result = predict_mobilenet(
        image_path,
        model,
        class_names
    )

    label = result["label"].strip().lower()

    is_pothole = (
        "pothole" in label
        and "no pothole" not in label
    )

    return {
        "category": (
            "Pothole" if is_pothole else None
        ),
        "label": result["label"],
        "confidence": result["confidence"]
    }


# ==================================================
# GARBAGE CLASSIFICATION
# ==================================================

def classify_garbage(image_path: str):

    model, class_names = load_waste_model()

    result = predict_mobilenet(
        image_path,
        model,
        class_names
    )

    label = result["label"].strip().lower()

    is_garbage = label in {
        "garbage",
        "trash"
    }

    return {
        "category": (
            "Garbage" if is_garbage else None
        ),
        "label": result["label"],
        "confidence": result["confidence"]
    }


# ==================================================
# DRAINAGE CLASSIFICATION
# ==================================================

def classify_drainage(image_path: str):

    model = load_drainage_model()

    results = model.predict(
        source=image_path,
        conf=0.01,
        verbose=False
    )

    detections = []

    for result in results:

        if result.boxes is None:
            continue

        names = result.names

        for box in result.boxes:

            class_id = int(
                box.cls.item()
            )

            if isinstance(names, dict):
                label = names[class_id]
            else:
                label = names[class_id]

            confidence = float(
                box.conf.item()
            )

            normalized_label = str(
                label
            ).strip().lower()

            if (
                "not overflowing" in normalized_label
                or "not overflow" in normalized_label
            ):
                continue

            if any(
                word in normalized_label
                for word in (
                    "overflow",
                    "repair",
                    "drain"
                )
            ):

                detections.append({
                    "category": "Drainage",
                    "label": str(label),
                    "confidence": confidence
                })

    if not detections:

        return {
            "category": None,
            "label": None,
            "confidence": 0.0
        }

    return max(
        detections,
        key=lambda item: item["confidence"]
    )
def classify_water_leakage(image_path: str):

    label, confidence = predict_water_leakage_image(image_path)

    is_leakage = label.strip().lower() == "water_leakage"

    return {
        "category": "Water Leakage" if is_leakage else None,
        "label": label,
        "confidence": confidence / 100.0
    }


# ==================================================
# MAIN CLASSIFICATION FUNCTION
# ==================================================

def classify_complaint(
    image_path: str,
    selected_category: str | None = None
) -> dict[str, Any]:

    validate_image(image_path)

    if (
        selected_category is not None
        and selected_category not in SUPPORTED_CATEGORIES
    ):

        raise ValueError(
            f"Unsupported category: {selected_category}"
        )

    model_functions = {
    "Pothole": classify_pothole,
    "Garbage": classify_garbage,
    "Drainage": classify_drainage,
    "Water Leakage": classify_water_leakage
}

    predictions = {}
    errors = {}
    candidates = []

    # Run all three specialist models.

    for category, function in model_functions.items():

        try:

            result = function(image_path)

            predictions[category] = result

            if (
                result.get("category") == category
                and float(result.get("confidence", 0.0)) >= 0.50
            ):

                candidates.append({
                    "category": category,
                    "label": result.get("label"),
                    "confidence": float(
                        result.get("confidence", 0.0)
                    )
                })

        except Exception as error:

            errors[category] = (
                f"{type(error).__name__}: {error}"
            )

    predicted_category = None
    confidence = None
    prediction_label = None

    ambiguous = len(candidates) > 1

    if len(candidates) == 1:

        best = candidates[0]

        predicted_category = best["category"]
        confidence = best["confidence"]
        prediction_label = best["label"]

    # Determine final category.

    if selected_category is not None:

        final_category = selected_category

        message = (
            f"Citizen-selected category: {selected_category}."
        )

    elif ambiguous:

        final_category = None

        message = (
            "Multiple models detected possible issues. "
            "Please choose the category manually."
        )

    elif predicted_category is None:

        final_category = None

        message = (
            "No supported issue was identified. "
            "Please select the category manually."
        )

    elif confidence >= 0.80:

        final_category = predicted_category

        message = (
            f"High-confidence prediction: {predicted_category}."
        )

    elif confidence >= 0.50:

        final_category = predicted_category

        message = (
            f"AI suggests {predicted_category}. "
            "Please confirm or correct the category."
        )

    else:

        final_category = None

        message = (
            "Low-confidence prediction. "
            "Please select the category manually."
        )

    if errors:

        message += " Model errors: " + " | ".join(
            f"{key}: {value}"
            for key, value in errors.items()
        )

    if (
        predicted_category
        and confidence is not None
        and confidence >= 0.80
        and not ambiguous
    ):

        status = "auto"

    elif (
        predicted_category
        and confidence is not None
        and confidence >= 0.50
        and not ambiguous
    ):

        status = "confirm"

    else:

        status = "manual"

    return {
        "predicted_category": predicted_category,
        "model_prediction": predicted_category,
        "prediction_label": prediction_label,
        "selected_category": final_category,
        "confidence": confidence,
        "image_valid": True,
        "needs_manual_review": status != "auto",
        "classification_status": status,
        "model_available": bool(predictions),
        "model_predictions": predictions,
        "model_errors": errors,
        "message": message
    }


# ==================================================
# COMMAND LINE TESTING
# ==================================================

if __name__ == "__main__":
    if len(sys.argv) != 2:

        print(
            'Usage: python classifier.py "FULL_IMAGE_PATH"'
        )

        raise SystemExit(1)

    try:

        result = classify_complaint(
            sys.argv[1]
        )

        print("\n========== CIVICTRUST AI ==========")

        print(
            "Prediction:",
            result["predicted_category"]
        )

        print(
            "Confidence:",
            result["confidence"]
        )

        print(
            "Decision:",
            result["classification_status"]
        )

        print(
            "Model predictions:",
            result["model_predictions"]
        )

        print(
            "Model errors:",
            result["model_errors"]
        )

        print(
            "Message:",
            result["message"]
        )

        print("===================================")

    except Exception as error:

        print(
            f"Classification failed: {type(error).__name__}: {error}"
        )
