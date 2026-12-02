
from pathlib import Path
from collections import Counter

import torch
from torch import nn
from torch.utils.data import DataLoader
from torchvision import models, transforms
from datasets import load_dataset
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    accuracy_score,
)


# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = BASE_DIR / "models" / "waste_classifier.pth"

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
BATCH_SIZE = 16

print("Evaluation device:", DEVICE)


# Load the existing checkpoint
print("\nLoading existing Garbage model...")

checkpoint = torch.load(
    MODEL_PATH,
    map_location=DEVICE,
    weights_only=True,
)

class_names = checkpoint["class_names"]

print("Model classes:", class_names)


# Load the cached dataset
print("\nLoading Garbage validation dataset...")

dataset = load_dataset(
    "dmedhi/garbage-image-classification-detection"
)

validation_data = dataset["validation"]


# Image preprocessing must match training
validation_transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])


# Prepare validation dataset
class WasteDataset(torch.utils.data.Dataset):

    def __init__(self, hf_dataset, transform):
        self.dataset = hf_dataset
        self.transform = transform
        self.class_to_idx = checkpoint["class_to_idx"]

    def __len__(self):
        return len(self.dataset)

    def __getitem__(self, index):
        row = self.dataset[index]

        image = row["image"].convert("RGB")
        image = self.transform(image)

        label = self.class_to_idx[row["class_name"]]

        return image, label


validation_dataset = WasteDataset(
    validation_data,
    validation_transform,
)

validation_loader = DataLoader(
    validation_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0,
)


# Rebuild the same MobileNetV3-Small architecture
print("\nPreparing MobileNetV3-Small...")

model = models.mobilenet_v3_small(weights=None)

input_features = model.classifier[3].in_features

model.classifier[3] = nn.Linear(
    input_features,
    len(class_names),
)

model.load_state_dict(checkpoint["model_state_dict"])
model = model.to(DEVICE)
model.eval()


# Evaluate
print("\nEvaluating model...")

all_labels = []
all_predictions = []

with torch.no_grad():

    for images, labels in validation_loader:

        images = images.to(DEVICE)

        outputs = model(images)
        predictions = outputs.argmax(dim=1)

        all_labels.extend(labels.tolist())
        all_predictions.extend(predictions.cpu().tolist())


# Calculate metrics
accuracy = accuracy_score(
    all_labels,
    all_predictions,
)

print("\n" + "=" * 55)
print("GARBAGE CLASSIFIER EVALUATION RESULTS")
print("=" * 55)

print(f"\nValidation images: {len(all_labels)}")
print(f"Accuracy: {accuracy:.2%}")


print("\nCLASSIFICATION REPORT")
print(
    classification_report(
        all_labels,
        all_predictions,
        labels=list(range(len(class_names))),
        target_names=class_names,
        zero_division=0,
    )
)


print("\nCONFUSION MATRIX")

matrix = confusion_matrix(
    all_labels,
    all_predictions,
    labels=list(range(len(class_names))),
)

print("Class order:", class_names)
print(matrix)

print("\nEvaluation completed.")
print("Original model weights were not modified.")