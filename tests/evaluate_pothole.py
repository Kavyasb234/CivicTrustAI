
from pathlib import Path
import csv
import shutil

import torch
import torch.nn as nn
from torchvision import models, transforms
from PIL import Image

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
    classification_report
)

# ==================================================
# PROJECT CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent

TEST_DIR = BASE_DIR / "datasets" / "pothole-reviewed-test"

OUTPUT_DIR = BASE_DIR / "tests" / "pothole_evaluation"

CLASS_NAMES = ["no pothole", "pothole"]

MODEL_FILES = {
    "Pothole V1": BASE_DIR / "models" / "pothole_classifier.pth",
    "Pothole V2": BASE_DIR / "models" / "pothole_classifier_v2.pth"
}

DEVICE = torch.device(
    "cuda" if torch.cuda.is_available() else "cpu"
)

TRANSFORM = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        [0.485, 0.456, 0.406],
        [0.229, 0.224, 0.225]
    )
])


# ==================================================
# LOAD MODEL
# ==================================================

def load_model(model_path):

    checkpoint = torch.load(
        model_path,
        map_location=DEVICE,
        weights_only=False
    )

    state = checkpoint.get(
        "state_dict",
        checkpoint.get("model_state_dict", checkpoint)
    )

    saved_classes = checkpoint.get("class_names")

    if saved_classes and list(saved_classes) != CLASS_NAMES:
        raise ValueError(
            f"Unexpected class order: {saved_classes}"
        )

    model = models.mobilenet_v3_small(
        weights=None
    )

    model.classifier[3] = nn.Linear(
        model.classifier[3].in_features,
        len(CLASS_NAMES)
    )

    model.load_state_dict(state)

    model.to(DEVICE)
    model.eval()

    return model


# ==================================================
# PREDICT SINGLE IMAGE
# ==================================================

def predict_image(model, image_path):

    with Image.open(image_path) as image:

        tensor = TRANSFORM(
            image.convert("RGB")
        ).unsqueeze(0).to(DEVICE)

    with torch.inference_mode():

        output = model(tensor)

        probabilities = torch.softmax(
            output,
            dim=1
        )[0]

        predicted_class = int(
            probabilities.argmax().item()
        )

        confidence = float(
            probabilities[predicted_class].item()
        )

    return predicted_class, confidence


# ==================================================
# EVALUATE MODEL
# ==================================================

def evaluate_model(model_name, model_path):

    print(f"\n========== {model_name} ==========")

    model = load_model(model_path)

    actual = []
    predicted = []
    errors = []

    for class_index, class_name in enumerate(CLASS_NAMES):

        folder = TEST_DIR / class_name

        if not folder.exists():
            raise FileNotFoundError(folder)

        image_files = [
            path for path in folder.iterdir()
            if path.is_file()
            and path.suffix.lower() in (
                ".jpg", ".jpeg", ".png", ".webp"
            )
        ]

        for image_path in sorted(image_files):

            prediction, confidence = predict_image(
                model,
                image_path
            )

            actual.append(class_index)
            predicted.append(prediction)

            if prediction != class_index:

                errors.append({
                    "image": image_path,
                    "actual": CLASS_NAMES[class_index],
                    "predicted": CLASS_NAMES[prediction],
                    "confidence": confidence
                })

    # Metrics

    accuracy = accuracy_score(actual, predicted)

    precision = precision_score(
        actual,
        predicted,
        zero_division=0
    )

    recall = recall_score(
        actual,
        predicted,
        zero_division=0
    )

    f1 = f1_score(
        actual,
        predicted,
        zero_division=0
    )

    matrix = confusion_matrix(
        actual,
        predicted,
        labels=[0, 1]
    )

    print("Test images:", len(actual))

    print(f"Accuracy:  {accuracy * 100:.2f}%")
    print(f"Precision: {precision:.4f}")
    print(f"Recall:    {recall:.4f}")
    print(f"F1-score:  {f1:.4f}")

    print("\nConfusion Matrix:")
    print(matrix)

    print("\nClassification Report:")

    print(classification_report(
        actual,
        predicted,
        labels=[0, 1],
        target_names=CLASS_NAMES,
        zero_division=0
    ))

    # Save misclassified images

    model_folder = OUTPUT_DIR / model_name.replace(" ", "_")
    error_folder = model_folder / "misclassified_images"

    error_folder.mkdir(
        parents=True,
        exist_ok=True
    )

    for item in errors:

        source = item["image"]

        destination = (
            error_folder
            / f"{item['actual']}_predicted_as_{item['predicted']}_{source.name}"
        )

        shutil.copy2(
            source,
            destination
        )

    # Save CSV report

    csv_path = model_folder / "misclassification_report.csv"

    with open(
        csv_path,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=[
                "image",
                "actual",
                "predicted",
                "confidence"
            ]
        )

        writer.writeheader()

        for item in errors:

            writer.writerow({
                "image": item["image"].name,
                "actual": item["actual"],
                "predicted": item["predicted"],
                "confidence": round(
                    item["confidence"], 4
                )
            })

    print("\nMisclassified images:", len(errors))
    print("Error images saved:", error_folder)
    print("CSV report saved:", csv_path)

    return {
        "model": model_name,
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "errors": len(errors)
    }


# ==================================================
# MAIN
# ==================================================

if __name__ == "__main__":

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    results = []

    print("CIVICTRUST AI - POTHOLE MODEL EVALUATION")
    print("Device:", DEVICE)

    for name, path in MODEL_FILES.items():

        if not path.exists():
            raise FileNotFoundError(path)

        results.append(
            evaluate_model(name, path)
        )

    print("\n========== FINAL COMPARISON ==========")

    print(
        f"{'Model':<15}"
        f"{'Accuracy':<12}"
        f"{'Precision':<12}"
        f"{'Recall':<12}"
        f"{'F1-score':<12}"
        f"{'Errors':<8}"
    )

    for result in results:

        print(
            f"{result['model']:<15}"
            f"{result['accuracy'] * 100:<12.2f}"
            f"{result['precision']:<12.4f}"
            f"{result['recall']:<12.4f}"
            f"{result['f1']:<12.4f}"
            f"{result['errors']:<8}"
        )

    print("\nEvaluation completed successfully!")
