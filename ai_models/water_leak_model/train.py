"""Train the binary water-leakage classifier.

Classes:
    water_leakage     -> leaking / broken pipes, public taps, water connections
    no_water_leakage  -> negatives

Uses a pretrained ResNet18 (transfer learning) with a short head-warmup phase,
then full fine-tuning with a cosine schedule. The best checkpoint by
validation macro F1 is saved. Run prepare_dataset.py first.
"""

from pathlib import Path
import copy
import json

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torchvision import datasets, transforms, models
from torchvision.models import ResNet18_Weights
from sklearn.metrics import accuracy_score, f1_score

# Configuration
DATA_DIR = Path("dataset")
MODEL_PATH = Path("water_leakage_model.pth")
CLASS_PATH = Path("class_names.json")
HISTORY_PATH = Path("training_history.json")

WARMUP_EPOCHS = 3
FINE_TUNE_EPOCHS = 22
BATCH_SIZE = 32
WARMUP_LR = 1e-3
FINE_TUNE_LR = 3e-4
LABEL_SMOOTHING = 0.1
PATIENCE = 6

# Select device
if torch.backends.mps.is_available():
    device = torch.device("mps")
elif torch.cuda.is_available():
    device = torch.device("cuda")
else:
    device = torch.device("cpu")

print("Using device:", device)

# Image transformations
train_transform = transforms.Compose([
    transforms.RandomResizedCrop(224, scale=(0.7, 1.0)),
    transforms.RandomHorizontalFlip(),
    transforms.RandomRotation(15),
    transforms.ColorJitter(
        brightness=0.2,
        contrast=0.2,
        saturation=0.2,
    ),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
    transforms.RandomErasing(p=0.25),
])

validation_transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])

# Load datasets
train_dataset = datasets.ImageFolder(DATA_DIR / "train", transform=train_transform)
val_dataset = datasets.ImageFolder(DATA_DIR / "val", transform=validation_transform)

print("Class mapping:", train_dataset.class_to_idx)
print("Training images:", len(train_dataset))
print("Validation images:", len(val_dataset))

if train_dataset.class_to_idx != val_dataset.class_to_idx:
    raise ValueError("Training and validation class mappings differ.")

train_loader = DataLoader(train_dataset, batch_size=BATCH_SIZE, shuffle=True, num_workers=0)
val_loader = DataLoader(val_dataset, batch_size=BATCH_SIZE, shuffle=False, num_workers=0)

# Class weights for imbalance
counts = torch.bincount(
    torch.tensor(train_dataset.targets),
    minlength=len(train_dataset.classes),
).float()

class_weights = counts.sum() / (len(counts) * counts)
class_weights = class_weights.to(device)

print("Class counts:", counts.tolist())
print("Class weights:", class_weights.tolist())

# Training history, persisted so dashboards can visualise the run.
history = {
    "config": {
        "architecture": "resnet18",
        "image_size": 224,
        "warmup_epochs": WARMUP_EPOCHS,
        "fine_tune_epochs": FINE_TUNE_EPOCHS,
        "batch_size": BATCH_SIZE,
        "warmup_lr": WARMUP_LR,
        "fine_tune_lr": FINE_TUNE_LR,
        "label_smoothing": LABEL_SMOOTHING,
        "patience": PATIENCE,
        "classes": train_dataset.class_to_idx,
        "train_images": len(train_dataset),
        "val_images": len(val_dataset),
        "class_weights": [round(w, 4) for w in class_weights.tolist()],
    },
    "epochs": [],
    "summary": {},
}


def save_history(extra=None):
    if extra:
        history.update(extra)
    with HISTORY_PATH.open("w") as file:
        json.dump(history, file, indent=2)


save_history()

# Pretrained ResNet18
print("\nLoading pretrained ResNet18...")
model = models.resnet18(weights=ResNet18_Weights.DEFAULT)
model.fc = nn.Linear(model.fc.in_features, len(train_dataset.classes))
model = model.to(device)

criterion = nn.CrossEntropyLoss(weight=class_weights, label_smoothing=LABEL_SMOOTHING)


def run_epoch():
    model.train()
    running_loss = 0.0

    for images, labels in train_loader:
        images = images.to(device)
        labels = labels.to(device)

        optimizer.zero_grad()
        outputs = model(images)
        loss = criterion(outputs, labels)
        loss.backward()
        optimizer.step()

        running_loss += loss.item() * images.size(0)

    return running_loss / len(train_dataset)


def validate():
    model.eval()
    predictions, actual = [], []
    running_loss = 0.0

    with torch.no_grad():
        for images, labels in val_loader:
            images = images.to(device)
            labels = labels.to(device)
            outputs = model(images)
            running_loss += criterion(outputs, labels).item() * images.size(0)
            predictions.extend(outputs.argmax(dim=1).cpu().tolist())
            actual.extend(labels.tolist())

    return (
        accuracy_score(actual, predictions),
        f1_score(actual, predictions, average="macro", zero_division=0),
        running_loss / len(val_dataset),
    )


best_f1 = -1.0
best_accuracy = 0.0
best_weights = None
patience_counter = 0
epoch_number = 0


def maybe_save(accuracy, f1):
    global best_f1, best_accuracy, best_weights, patience_counter

    if f1 > best_f1 or (f1 == best_f1 and accuracy > best_accuracy):
        best_f1 = f1
        best_accuracy = accuracy
        best_weights = copy.deepcopy(model.state_dict())
        patience_counter = 0

        torch.save({
            "model_state_dict": best_weights,
            "class_to_idx": train_dataset.class_to_idx,
            "architecture": "resnet18",
            "image_size": 224,
        }, MODEL_PATH)

        with CLASS_PATH.open("w") as file:
            json.dump(train_dataset.class_to_idx, file, indent=4)

        print("Best model saved!")
        return True

    patience_counter += 1
    print("No improvement:", patience_counter)
    return False


# Phase 1: warm up the classifier head with the backbone frozen
for param in model.parameters():
    param.requires_grad = False
for param in model.fc.parameters():
    param.requires_grad = True

optimizer = torch.optim.AdamW(
    filter(lambda p: p.requires_grad, model.parameters()),
    lr=WARMUP_LR,
)

print("\n=== Phase 1: head warm-up ===")

for epoch in range(WARMUP_EPOCHS):
    epoch_number += 1
    train_loss = run_epoch()
    val_accuracy, val_f1, val_loss = validate()
    print(
        f"Epoch {epoch_number} | Loss: {train_loss:.4f}"
        f" | Val Accuracy: {val_accuracy:.4f} | Val Macro F1: {val_f1:.4f}"
    )
    maybe_save(val_accuracy, val_f1)

    history["epochs"].append({
        "epoch": epoch_number,
        "phase": "warmup",
        "train_loss": round(train_loss, 4),
        "val_loss": round(val_loss, 4),
        "val_accuracy": round(val_accuracy, 4),
        "val_macro_f1": round(val_f1, 4),
        "learning_rate": WARMUP_LR,
    })
    save_history()

# Phase 2: fine-tune the full network
for param in model.parameters():
    param.requires_grad = True

optimizer = torch.optim.AdamW(model.parameters(), lr=FINE_TUNE_LR)
scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
    optimizer, T_max=FINE_TUNE_EPOCHS
)

print("\n=== Phase 2: full fine-tuning ===")

for epoch in range(FINE_TUNE_EPOCHS):
    epoch_number += 1
    current_lr = optimizer.param_groups[0]["lr"]
    train_loss = run_epoch()
    val_accuracy, val_f1, val_loss = validate()
    scheduler.step()

    print(
        f"Epoch {epoch_number} | Loss: {train_loss:.4f}"
        f" | Val Accuracy: {val_accuracy:.4f} | Val Macro F1: {val_f1:.4f}"
    )

    maybe_save(val_accuracy, val_f1)

    history["epochs"].append({
        "epoch": epoch_number,
        "phase": "fine_tune",
        "train_loss": round(train_loss, 4),
        "val_loss": round(val_loss, 4),
        "val_accuracy": round(val_accuracy, 4),
        "val_macro_f1": round(val_f1, 4),
        "learning_rate": round(current_lr, 6),
    })
    save_history()

    if patience_counter >= PATIENCE:
        print("\nEarly stopping activated.")
        history["summary"]["early_stopped"] = True
        break

history["summary"].update({
    "epochs_run": epoch_number,
    "best_val_macro_f1": round(best_f1, 4),
    "best_val_accuracy": round(best_accuracy, 4),
    "early_stopped": history["summary"].get("early_stopped", False),
})
save_history()

print("\nTRAINING FINISHED")
print("Best validation Macro F1:", round(best_f1, 4))
print("Best validation Accuracy:", round(best_accuracy, 4))
print("Saved model:", MODEL_PATH.resolve())
print("Saved class names:", CLASS_PATH.resolve())
