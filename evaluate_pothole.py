
from pathlib import Path

import torch
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms
from sklearn.metrics import confusion_matrix

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "datasets" / "pothole-detection" / "test"
MODEL_PATH = ROOT / "models" / "pothole_classifier.pth"

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
IMAGE_SIZE = 224

transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])


def main():
    checkpoint = torch.load(
        MODEL_PATH,
        map_location=DEVICE,
        weights_only=True,
    )

    dataset = datasets.ImageFolder(DATA_DIR, transform=transform)
    loader = DataLoader(
        dataset,
        batch_size=16,
        shuffle=False,
        num_workers=0,
    )

    if dataset.classes != checkpoint["class_names"]:
        raise ValueError(
            f"Class mismatch: dataset={dataset.classes}, "
            f"model={checkpoint['class_names']}"
        )

    model = models.mobilenet_v3_small(weights=None)
    input_features = model.classifier[3].in_features
    model.classifier[3] = torch.nn.Linear(
        input_features,
        len(checkpoint["class_names"]),
    )
    model.load_state_dict(checkpoint["state_dict"])
    model.to(DEVICE)
    model.eval()

    names = checkpoint["class_names"]
    mistakes = []
    actual_labels = []
    predicted_labels = []

    with torch.no_grad():
        for images, labels in loader:
            outputs = model(images.to(DEVICE))
            predictions = outputs.argmax(dim=1).cpu()

            for i, prediction in enumerate(predictions):
                actual = labels[i].item()
                predicted = prediction.item()

                actual_labels.append(actual)
                predicted_labels.append(predicted)

                if actual != predicted:
                    image_path, _ = dataset.samples[
                        len(actual_labels) - 1
                    ]

                    mistakes.append({
                        "image": image_path,
                        "actual": names[actual],
                        "predicted": names[predicted],
                    })

    print("Test accuracy:", sum(
        actual == predicted
        for actual, predicted in zip(
            actual_labels, predicted_labels
        )
    ) / len(actual_labels))

    print("\nConfusion matrix:")
    print(confusion_matrix(
        actual_labels,
        predicted_labels,
        labels=list(range(len(names))),
    ))

    print(f"\nMisclassified images: {len(mistakes)}")

    for item in mistakes:
        print(f"\nImage: {item['image']}")
        print(f"Actual: {item['actual']}")
        print(f"Predicted: {item['predicted']}")

    report_path = ROOT / "models" / "pothole_misclassifications.txt"

    with report_path.open("w", encoding="utf-8") as file:
        for item in mistakes:
            file.write(f"Image: {item['image']}\n")
            file.write(f"Actual: {item['actual']}\n")
            file.write(f"Predicted: {item['predicted']}\n\n")

    print(f"\nMisclassification report saved to: {report_path}")


if __name__ == "__main__":
    main()

