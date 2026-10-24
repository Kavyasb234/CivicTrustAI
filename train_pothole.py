
from pathlib import Path
import copy
import random

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms
from sklearn.metrics import classification_report, confusion_matrix

# Reproducibility
SEED = 42
random.seed(SEED)
torch.manual_seed(SEED)

# Project paths
ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "datasets" / "pothole-detection"
MODEL_DIR = ROOT / "models"
MODEL_DIR.mkdir(parents=True, exist_ok=True)
MODEL_PATH = MODEL_DIR / "pothole_classifier.pth"

# Training settings
IMAGE_SIZE = 224
BATCH_SIZE = 16
EPOCHS = 8
LEARNING_RATE = 0.0005
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

# Image preprocessing
train_transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
    transforms.RandomHorizontalFlip(),
    transforms.RandomRotation(8),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])

eval_transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])


def main():
    print(f"Device: {DEVICE}")
    print(f"Dataset: {DATA_DIR}")

    required_dirs = [
        DATA_DIR / "train",
        DATA_DIR / "valid",
        DATA_DIR / "test",
    ]

    for directory in required_dirs:
        if not directory.is_dir():
            raise FileNotFoundError(f"Dataset folder not found: {directory}")

    train_dataset = datasets.ImageFolder(
        DATA_DIR / "train",
        transform=train_transform,
    )
    valid_dataset = datasets.ImageFolder(
        DATA_DIR / "valid",
        transform=eval_transform,
    )
    test_dataset = datasets.ImageFolder(
        DATA_DIR / "test",
        transform=eval_transform,
    )

    print("Class mapping:", train_dataset.class_to_idx)
    print(
        f"Images — train: {len(train_dataset)}, "
        f"validation: {len(valid_dataset)}, test: {len(test_dataset)}"
    )

    # Ensure all splits use the same class mapping.
    expected_classes = train_dataset.classes
    for name, dataset in [
        ("validation", valid_dataset),
        ("test", test_dataset),
    ]:
        if dataset.classes != expected_classes:
            raise ValueError(
                f"{name} classes {dataset.classes} do not match "
                f"training classes {expected_classes}"
            )

    train_loader = DataLoader(
        train_dataset,
        batch_size=BATCH_SIZE,
        shuffle=True,
        num_workers=0,
    )
    valid_loader = DataLoader(
        valid_dataset,
        batch_size=BATCH_SIZE,
        shuffle=False,
        num_workers=0,
    )
    test_loader = DataLoader(
        test_dataset,
        batch_size=BATCH_SIZE,
        shuffle=False,
        num_workers=0,
    )

    # Load pretrained MobileNetV3-Small.
    try:
        weights = models.MobileNet_V3_Small_Weights.DEFAULT
        model = models.mobilenet_v3_small(weights=weights)
    except Exception as exc:
        raise RuntimeError(
            "Could not load pretrained MobileNetV3-Small weights. "
            "Check your internet connection and try again."
        ) from exc

    # Freeze the feature extractor initially.
    for parameter in model.features.parameters():
        parameter.requires_grad = False

    input_features = model.classifier[3].in_features
    model.classifier[3] = nn.Linear(input_features, len(train_dataset.classes))
    model = model.to(DEVICE)

    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.Adam(
        model.classifier.parameters(),
        lr=LEARNING_RATE,
    )

    best_val_accuracy = -1.0
    best_state = copy.deepcopy(model.state_dict())

    for epoch in range(EPOCHS):
        model.train()
        total_loss = 0.0
        train_correct = 0
        train_total = 0

        for images, labels in train_loader:
            images = images.to(DEVICE)
            labels = labels.to(DEVICE)

            optimizer.zero_grad()
            outputs = model(images)
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer.step()

            total_loss += loss.item() * images.size(0)
            predictions = outputs.argmax(dim=1)
            train_correct += (predictions == labels).sum().item()
            train_total += labels.size(0)

        train_loss = total_loss / max(train_total, 1)
        train_accuracy = train_correct / max(train_total, 1)

        model.eval()
        valid_correct = 0
        valid_total = 0

        with torch.no_grad():
            for images, labels in valid_loader:
                images = images.to(DEVICE)
                labels = labels.to(DEVICE)

                outputs = model(images)
                predictions = outputs.argmax(dim=1)

                valid_correct += (predictions == labels).sum().item()
                valid_total += labels.size(0)

        valid_accuracy = valid_correct / max(valid_total, 1)

        print(
            f"Epoch {epoch + 1}/{EPOCHS} | "
            f"loss: {train_loss:.4f} | "
            f"train accuracy: {train_accuracy:.2%} | "
            f"validation accuracy: {valid_accuracy:.2%}"
        )

        if valid_accuracy > best_val_accuracy:
            best_val_accuracy = valid_accuracy
            best_state = copy.deepcopy(model.state_dict())

    # Restore the checkpoint with the best validation accuracy.
    model.load_state_dict(best_state)
    model.eval()

    # Evaluate once on the held-out test set.
    all_labels = []
    all_predictions = []

    with torch.no_grad():
        for images, labels in test_loader:
            outputs = model(images.to(DEVICE))
            predictions = outputs.argmax(dim=1).cpu().tolist()

            all_predictions.extend(predictions)
            all_labels.extend(labels.tolist())

    print("\nTest results:")
    print(
        classification_report(
            all_labels,
            all_predictions,
            labels=list(range(len(expected_classes))),
            target_names=expected_classes,
            zero_division=0,
        )
    )
    print("Confusion matrix:")
    print(confusion_matrix(
        all_labels,
        all_predictions,
        labels=list(range(len(expected_classes))),
    ))

    checkpoint = {
        "architecture": "mobilenet_v3_small",
        "class_names": expected_classes,
        "image_size": IMAGE_SIZE,
        "state_dict": model.state_dict(),
        "best_validation_accuracy": best_val_accuracy,
    }
    torch.save(checkpoint, MODEL_PATH)

    print(f"\nModel saved to: {MODEL_PATH}")
    print(
        "Remember: test results are estimates from this dataset, "
        "not a guarantee of real-world pothole detection."
    )


if __name__ == "__main__":
    main()

