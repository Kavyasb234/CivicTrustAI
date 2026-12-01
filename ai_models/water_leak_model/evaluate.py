"""Evaluate the saved water-leakage classifier on the held-out test set."""

from pathlib import Path

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torchvision import datasets, transforms, models
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    accuracy_score,
)

device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")

print("Testing on:", device)

transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])

test_dataset = datasets.ImageFolder("dataset/test", transform=transform)
test_loader = DataLoader(test_dataset, batch_size=32, shuffle=False, num_workers=0)

checkpoint = torch.load("water_leakage_model.pth", map_location=device)

model = models.resnet18(weights=None)
model.fc = nn.Linear(model.fc.in_features, len(test_dataset.classes))
model.load_state_dict(checkpoint["model_state_dict"])
model = model.to(device)
model.eval()

actual = []
predicted = []

# Test-time augmentation: average logits for the image and its horizontal flip.
with torch.no_grad():
    for images, labels in test_loader:
        images = images.to(device)

        outputs = model(images)
        flipped = model(torch.flip(images, dims=[3]))
        outputs = (outputs + flipped) / 2

        predictions = outputs.argmax(dim=1)

        actual.extend(labels.tolist())
        predicted.extend(predictions.cpu().tolist())

print("\n===== FINAL TEST RESULTS =====")
print("Total test images:", len(test_dataset))
print("Accuracy:", round(accuracy_score(actual, predicted) * 100, 2), "%")

print("\n===== CLASSIFICATION REPORT =====")
print(classification_report(
    actual,
    predicted,
    target_names=test_dataset.classes,
    digits=4,
    zero_division=0,
))

print("\n===== CONFUSION MATRIX =====")
print("Class order:", test_dataset.classes)
print(confusion_matrix(actual, predicted))

print("\nTESTING COMPLETED!")
