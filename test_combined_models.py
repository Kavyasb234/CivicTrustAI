
from pathlib import Path

import torch
import torch.nn as nn
from PIL import Image
from torchvision import models, transforms


# =====================================
# CONFIGURATION
# =====================================

ROOT = Path(__file__).resolve().parent
MODEL_DIR = ROOT / "models"

POTHOLE_MODEL_PATH = MODEL_DIR / "pothole_classifier_v2.pth"
WASTE_MODEL_PATH = MODEL_DIR / "waste_classifier.pth"

DEVICE = torch.device(
    "cuda" if torch.cuda.is_available() else "cpu"
)

IMAGE_SIZE = 224

IMAGE_TRANSFORM = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])


# =====================================
# LOAD A SAVED MODEL
# =====================================

def load_mobilenet(checkpoint_path, state_key):
    checkpoint = torch.load(
        checkpoint_path,
        map_location=DEVICE,
        weights_only=True,
    )

    class_names = checkpoint["class_names"]

    model = models.mobilenet_v3_small(weights=None)

    input_features = model.classifier[3].in_features

    model.classifier[3] = nn.Linear(
        input_features,
        len(class_names),
    )

    model.load_state_dict(checkpoint[state_key])
    model.to(DEVICE)
    model.eval()

    return model, class_names


# =====================================
# PREDICT WITH ONE MODEL
# =====================================

def predict_image(model, class_names, image_path):
    with Image.open(image_path) as image:
        image = image.convert("RGB")
        tensor = IMAGE_TRANSFORM(image).unsqueeze(0).to(DEVICE)

    with torch.no_grad():
        probabilities = torch.softmax(
            model(tensor),
            dim=1,
        )[0]

    index = int(probabilities.argmax().item())

    return {
        "label": class_names[index],
        "confidence": float(probabilities[index].item()),
    }


# =====================================
# MAIN TEST
# =====================================

def main():
    for path in [POTHOLE_MODEL_PATH, WASTE_MODEL_PATH]:
        if not path.is_file():
            raise FileNotFoundError(f"Model not found: {path}")

    print("Loading pothole model...")
    pothole_model, pothole_classes = load_mobilenet(
        POTHOLE_MODEL_PATH,
        "state_dict",
    )

    print("Loading waste model...")
    waste_model, waste_classes = load_mobilenet(
        WASTE_MODEL_PATH,
        "model_state_dict",
    )

    print("\nPothole model classes:", pothole_classes)
    print("Waste model classes:", waste_classes)

    print("\nBoth models loaded successfully.")
    print("This test does not yet combine their predictions.")
    print("It checks that both saved models can be loaded.")


if __name__ == "__main__":
    main()

