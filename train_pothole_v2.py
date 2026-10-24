
from pathlib import Path
import copy
import random

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms
from sklearn.metrics import classification_report, confusion_matrix

SEED = 42
random.seed(SEED)
torch.manual_seed(SEED)

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "datasets" / "pothole-detection"
MODEL_DIR = ROOT / "models"
MODEL_DIR.mkdir(parents=True, exist_ok=True)

MODEL_PATH = MODEL_DIR / "pothole_classifier_v2.pth"

IMAGE_SIZE = 224
BATCH_SIZE = 16
EPOCHS = 10
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

mean = [0.485, 0.456, 0.406]
std = [0.229, 0.224, 0.225]

train_transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
    transforms.RandomHorizontalFlip(p=0.5),
    transforms.RandomRotation(12),
    transforms.ColorJitter(
        brightness=0.15,
        contrast=0.15,
        saturation=0.10,
    ),
    transforms.ToTensor(),
    transforms.Normalize(mean=mean, std=std),
])

eval_transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
    transforms.ToTensor(),
    transforms.Normalize(mean=mean, std=std),
])


def main():
    print(f"Device: {DEVICE}")
    print(f"Dataset: {DATA_DIR}")

    for split in ["train", "valid", "test"]:
        if not (DATA_DIR / split).is_dir():
            raise FileNotFoundError(f"Missing folder: {DATA_DIR / split}")

    train_ds = datasets.ImageFolder(
        DATA_DIR / "train",
        transform=train_transform,
    )
    valid_ds = datasets.ImageFolder(
        DATA_DIR / "valid",
        transform=eval_transform,
    )
    test_ds = datasets.ImageFolder(
        DATA_DIR / "test",
        transform=eval_transform,
    )

    classes = train_ds.classes
    print("Class mapping:", train_ds.class_to_idx)
    print(
        f"Images — train: {len(train_ds)}, "
        f"validation: {len(valid_ds)}, test: {len(test_ds)}"
    )

    if valid_ds.classes != classes or test_ds.classes != classes:
        raise ValueError("Class names differ between dataset splits.")

    train_loader = DataLoader(
        train_ds, batch_size=BATCH_SIZE,
        shuffle=True, num_workers=0,
    )
    valid_loader = DataLoader(
        valid_ds, batch_size=BATCH_SIZE,
        shuffle=False, num_workers=0,
    )
    test_loader = DataLoader(
        test_ds, batch_size=BATCH_SIZE,
        shuffle=False, num_workers=0,
    )

    weights = models.MobileNet_V3_Small_Weights.DEFAULT
    model = models.mobilenet_v3_small(weights=weights)

    # Freeze the feature extractor first.
    for parameter in model.features.parameters():
        parameter.requires_grad = False

    # Unfreeze the last feature block for limited fine-tuning.
    for parameter in model.features[-2:].parameters():
        parameter.requires_grad = True

    input_features = model.classifier[3].in_features
    model.classifier[3] = nn.Linear(input_features, len(classes))
    model = model.to(DEVICE)

    criterion = nn.CrossEntropyLoss()

    # Use a smaller learning rate for pretrained feature layers.
    optimizer = torch.optim.Adam([
        {
            "params": [
                p for p in model.features.parameters()
                if p.requires_grad
            ],
            "lr": 0.00001,
        },
        {
            "params": model.classifier.parameters(),
            "lr": 0.0001,
        },
    ])

    best_val_accuracy = -1.0
    best_state = copy.deepcopy(model.state_dict())

    for epoch in range(EPOCHS):
        model.train()

        # Keep frozen feature blocks in evaluation mode.
        model.features[:-2].eval()

        total_loss = 0.0
        correct = 0
        total = 0

        for images, labels in train_loader:
            images = images.to(DEVICE)
            labels = labels.to(DEVICE)

            optimizer.zero_grad()
            outputs = model(images)
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer.step()

            total_loss += loss.item() * images.size(0)
            correct += (outputs.argmax(1) == labels).sum().item()
            total += labels.size(0)

        train_loss = total_loss / max(total, 1)
        train_accuracy = correct / max(total, 1)

        model.eval()
        val_correct = 0
        val_total = 0

        with torch.no_grad():
            for images, labels in valid_loader:
                outputs = model(images.to(DEVICE))
                predictions = outputs.argmax(1).cpu()
                val_correct += (predictions == labels).sum().item()
                val_total += labels.size(0)

        val_accuracy = val_correct / max(val_total, 1)

        print(
            f"Epoch {epoch + 1}/{EPOCHS} | "
            f"loss: {train_loss:.4f} | "
            f"train accuracy: {train_accuracy:.2%} | "
            f"validation accuracy: {val_accuracy:.2%}"
        )

        if val_accuracy > best_val_accuracy:
            best_val_accuracy = val_accuracy
            best_state = copy.deepcopy(model.state_dict())

    model.load_state_dict(best_state)
    model.eval()

    all_labels = []
    all_predictions = []

    with torch.no_grad():
        for images, labels in test_loader:
            outputs = model(images.to(DEVICE))
            all_predictions.extend(outputs.argmax(1).cpu().tolist())
            all_labels.extend(labels.tolist())

    print("\nTest results:")
    print(classification_report(
        all_labels,
        all_predictions,
        labels=list(range(len(classes))),
        target_names=classes,
        zero_division=0,
    ))

    print("Confusion matrix:")
    print(confusion_matrix(
        all_labels,
        all_predictions,
        labels=list(range(len(classes))),
    ))

    torch.save({
        "architecture": "mobilenet_v3_small",
        "class_names": classes,
        "image_size": IMAGE_SIZE,
        "state_dict": model.state_dict(),
        "best_validation_accuracy": best_val_accuracy,
    }, MODEL_PATH)

    print(f"\nNew model saved to: {MODEL_PATH}")


if __name__ == "__main__":
    main()

