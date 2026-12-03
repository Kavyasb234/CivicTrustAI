import json
from pathlib import Path

import torch
import torch.nn as nn
from torchvision import models, transforms
from PIL import Image


MODEL_DIR = Path(__file__).resolve().parent / "ai_models" / "water_leak_model"
MODEL_PATH = MODEL_DIR / "water_leakage_model.pth"
CLASS_NAMES_PATH = MODEL_DIR / "class_names.json"

DEVICE = torch.device("mps" if torch.backends.mps.is_available() else "cpu")

_model = None
_class_names = None

image_transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])


def load_water_leakage_model():
    global _model, _class_names

    if _model is None:
        with open(CLASS_NAMES_PATH, "r") as file:
            class_mapping = json.load(file)

        _class_names = {
            index: name for name, index in class_mapping.items()
        }

        checkpoint = torch.load(MODEL_PATH, map_location=DEVICE)

        _model = models.resnet18(weights=None)
        _model.fc = nn.Linear(
            _model.fc.in_features,
            len(_class_names)
        )

        _model.load_state_dict(checkpoint["model_state_dict"])
        _model.to(DEVICE)
        _model.eval()

    return _model, _class_names


def predict_water_leakage_image(image):
    model, class_names = load_water_leakage_model()

    if not isinstance(image, Image.Image):
        image = Image.open(image)

    image = image.convert("RGB")
    input_tensor = image_transform(image).unsqueeze(0).to(DEVICE)

    with torch.no_grad():
        outputs = model(input_tensor)
        probabilities = torch.softmax(outputs, dim=1)
        confidence, predicted_index = torch.max(probabilities, dim=1)

    predicted_class = class_names[predicted_index.item()]
    confidence_percentage = confidence.item() * 100

    return predicted_class, confidence_percentage
