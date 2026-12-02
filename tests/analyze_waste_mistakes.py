
from pathlib import Path
import csv

import torch
from torch import nn
from torch.utils.data import DataLoader
from torchvision import models, transforms
from datasets import load_dataset
from PIL import Image


# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = BASE_DIR / "models" / "waste_classifier.pth"

OUTPUT_DIR = BASE_DIR / "tests" / "waste_evaluation"
IMAGE_DIR = OUTPUT_DIR / "misclassified_images"

IMAGE_DIR.mkdir(parents=True, exist_ok=True)

CSV_PATH = OUTPUT_DIR / "misclassification_report.csv"

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
BATCH_SIZE = 16


# Load model
print("Loading Garbage classifier...")

checkpoint = torch.load(
    MODEL_PATH,
    map_location=DEVICE,
    weights_only=True,
)

class_names = checkpoint["class_names"]
class_to_idx = checkpoint["class_to_idx"]

model = models.mobilenet_v3_small(weights=None)

input_features = model.classifier[3].in_features
model.classifier[3] = nn.Linear(
    input_features,
    len(class_names),
)

model.load_state_dict(checkpoint["model_state_dict"])
model = model.to(DEVICE)
model.eval()


# Load validation dataset
print("Loading validation dataset...")

dataset = load_dataset(
    "dmedhi/garbage-image-classification-detection"
)

validation_data = dataset["validation"]


# Same preprocessing used during training
transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225],
    ),
])


class WasteDataset(torch.utils.data.Dataset):

    def __init__(self, data):
        self.data = data

    def __len__(self):
        return len(self.data)

    def __getitem__(self, index):
        row = self.data[index]

        image = row["image"].convert("RGB")
        tensor = transform(image)

        label = class_to_idx[row["class_name"]]

        return tensor, label, index


loader = DataLoader(
    WasteDataset(validation_data),
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0,
)


# Find incorrect predictions
print("\nAnalyzing incorrect predictions...")

mistakes = []

with torch.no_grad():

    for images, labels, indices in loader:

        images = images.to(DEVICE)

        outputs = model(images)

        probabilities = torch.softmax(outputs, dim=1)

        predictions = outputs.argmax(dim=1)

        for i in range(len(labels)):

            actual_idx = labels[i].item()
            predicted_idx = predictions[i].item()

            if actual_idx != predicted_idx:

                original_index = indices[i].item()

                row = validation_data[original_index]

                actual_name = class_names[actual_idx]
                predicted_name = class_names[predicted_idx]

                filename = (
                    f"{original_index:04d}_"
                    f"actual_{actual_name}_"
                    f"predicted_{predicted_name}.jpg"
                )

                image_path = IMAGE_DIR / filename

                original_image = row["image"].convert("RGB")
                original_image.save(image_path, quality=95)

                mistakes.append({
                    "image_index": original_index,
                    "actual_class": actual_name,
                    "predicted_class": predicted_name,
                    "confidence": round(
                        probabilities[i][predicted_idx].item(),
                        4,
                    ),
                    "image_path": str(image_path),
                })


# Save CSV report
with open(
    CSV_PATH,
    "w",
    newline="",
    encoding="utf-8",
) as file:

    writer = csv.DictWriter(
        file,
        fieldnames=[
            "image_index",
            "actual_class",
            "predicted_class",
            "confidence",
            "image_path",
        ],
    )

    writer.writeheader()
    writer.writerows(mistakes)


# Summary
print("\n" + "=" * 50)
print("GARBAGE MODEL MISCLASSIFICATION SUMMARY")
print("=" * 50)

print("Total validation images:", len(validation_data))
print("Incorrect predictions:", len(mistakes))

print("\nErrors by actual class:")

for name, count in sorted(
    __import__("collections").Counter(
        item["actual_class"] for item in mistakes
    ).items()
):
    print(name, ":", count)

print("\nErrors by predicted class:")

for name, count in sorted(
    __import__("collections").Counter(
        item["predicted_class"] for item in mistakes
    ).items()
):
    print(name, ":", count)

print("\nCSV report:", CSV_PATH)
print("Images saved:", IMAGE_DIR)
print("\nAnalysis completed.")
