from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parents[2]

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from classifier import classify_complaint


def predict_civic_issue(image_path: str) -> dict:
    result = classify_complaint(image_path)

    return {
        "predicted_category": result.get("predicted_category"),
        "confidence": result.get("confidence"),
        "classification_status": result.get("classification_status"),
        "message": result.get("message"),
        "model_predictions": result.get("model_predictions"),
        "model_errors": result.get("model_errors")
    }