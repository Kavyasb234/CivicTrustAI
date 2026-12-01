"""Classify a single image as water leakage or no water leakage."""

import sys
import json

import torch
import torch.nn as nn
from PIL import Image
from torchvision import transforms, models

device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")

with open("class_names.json", "r") as file:
    class_mapping = json.load(file)

class_names = {index: name for name, index in class_mapping.items()}

checkpoint = torch.load("water_leakage_model.pth", map_location=device)

model = models.resnet18(weights=None)
model.fc = nn.Linear(model.fc.in_features, len(class_names))
model.load_state_dict(checkpoint["model_state_dict"])
model = model.to(device)
model.eval()

transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])

if len(sys.argv) < 2:
    print("Usage: python predict.py path/to/image.jpg")
    sys.exit(1)

image_path = sys.argv[1]

try:
    image = Image.open(image_path).convert("RGB")
    image = transform(image).unsqueeze(0).to(device)

    with torch.no_grad():
        outputs = model(image)
        probabilities = torch.softmax(outputs, dim=1)[0]

    predicted_index = probabilities.argmax().item()
    predicted_class = class_names[predicted_index]
    confidence = probabilities[predicted_index].item() * 100

    print("\n===== WATER LEAKAGE CLASSIFICATION RESULT =====")
    print("Image:", image_path)
    print("Prediction:", predicted_class)
    print("Confidence:", round(confidence, 2), "%")

except Exception as error:
    print("Error:", error)
