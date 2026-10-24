
from pathlib import Path
from collections import Counter

import torch
from torch import nn
from torch.utils.data import DataLoader
from torchvision import models, transforms
from datasets import load_dataset
from sklearn.metrics import classification_report


# -----------------------------
# Configuration
# -----------------------------

MODEL_DIR = Path("models")
MODEL_DIR.mkdir(exist_ok=True)

MODEL_PATH = MODEL_DIR / "waste_classifier.pth"

BATCH_SIZE = 16
EPOCHS = 5
LEARNING_RATE = 0.001

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

print(f"Training device: {DEVICE}")


# -----------------------------
# Load dataset
# -----------------------------

print("Loading waste dataset...")

dataset = load_dataset(
    "dmedhi/garbage-image-classification-detection"
)

train_data = dataset["train"]
validation_data = dataset["validation"]

# Build a consistent label mapping.
class_names = sorted(set(train_data["class_name"]))

class_to_idx = {
    name: index for index, name in enumerate(class_names)
}

print("Classes:", class_names)
print("Training examples:", len(train_data))
print("Validation examples:", len(validation_data))


# -----------------------------
# Image transformations
# -----------------------------

train_transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.RandomHorizontalFlip(),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])

validation_transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])


# -----------------------------
# Dataset adapter
# -----------------------------

class WasteDataset(torch.utils.data.Dataset):
    def __init__(self, hf_dataset, transform):
        self.dataset = hf_dataset
        self.transform = transform

    def __len__(self):
        return len(self.dataset)

    def __getitem__(self, index):
        row = self.dataset[index]

        image = row["image"].convert("RGB")
        image = self.transform(image)

        label = class_to_idx[row["class_name"]]

        return image, label


train_dataset = WasteDataset(train_data, train_transform)
validation_dataset = WasteDataset(
    validation_data,
    validation_transform,
)

train_loader = DataLoader(
    train_dataset,
    batch_size=BATCH_SIZE,
    shuffle=True,
    num_workers=0,
)

validation_loader = DataLoader(
    validation_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0,
)


# -----------------------------
# Load pretrained MobileNetV3
# -----------------------------

print("Loading pretrained MobileNetV3...")

weights = models.MobileNet_V3_Small_Weights.DEFAULT
model = models.mobilenet_v3_small(weights=weights)

# Replace the final layer for our seven classes.
input_features = model.classifier[3].in_features

model.classifier[3] = nn.Linear(
    input_features,
    len(class_names),
)

model = model.to(DEVICE)

criterion = nn.CrossEntropyLoss()

optimizer = torch.optim.Adam(
    model.parameters(),
    lr=LEARNING_RATE,
)


# -----------------------------
# Training and validation
# -----------------------------

for epoch in range(EPOCHS):
    model.train()

    running_loss = 0.0
    correct = 0
    total = 0

    print(f"\nEpoch {epoch + 1}/{EPOCHS}")

    for images, labels in train_loader:
        images = images.to(DEVICE)
        labels = labels.to(DEVICE)

        optimizer.zero_grad()

        outputs = model(images)
        loss = criterion(outputs, labels)

        loss.backward()
        optimizer.step()

        running_loss += loss.item() * images.size(0)

        predictions = outputs.argmax(dim=1)
        correct += (predictions == labels).sum().item()
        total += labels.size(0)

    train_loss = running_loss / total
    train_accuracy = correct / total

    model.eval()

    validation_correct = 0
    validation_total = 0

    all_labels = []
    all_predictions = []

    with torch.no_grad():
        for images, labels in validation_loader:
            images = images.to(DEVICE)
            labels = labels.to(DEVICE)

            outputs = model(images)
            predictions = outputs.argmax(dim=1)

            validation_correct += (
                predictions == labels
            ).sum().item()

            validation_total += labels.size(0)

            all_labels.extend(labels.cpu().tolist())
            all_predictions.extend(predictions.cpu().tolist())

    validation_accuracy = (
        validation_correct / validation_total
    )

    print(f"Training loss: {train_loss:.4f}")
    print(f"Training accuracy: {train_accuracy:.2%}")
    print(f"Validation accuracy: {validation_accuracy:.2%}")


# -----------------------------
# Save model and metadata
# -----------------------------

torch.save(
    {
        "model_state_dict": model.state_dict(),
        "class_names": class_names,
        "class_to_idx": class_to_idx,
        "architecture": "mobilenet_v3_small",
    },
    MODEL_PATH,
)

print(f"\nModel saved to: {MODEL_PATH}")

print("\nValidation classification report:")

print(
    classification_report(
        all_labels,
        all_predictions,
        labels=list(range(len(class_names))),
        target_names=class_names,
        zero_division=0,
    )
)

print("\nTraining completed.")

