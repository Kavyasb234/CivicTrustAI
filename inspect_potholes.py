
from pathlib import Path
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "models" / "pothole_misclassifications.txt"

with REPORT.open("r", encoding="utf-8") as file:
    lines = file.read().splitlines()

missed = []

entry = {}

for line in lines:
    if line.startswith("Image: "):
        if entry and entry.get("actual") == "pothole" and entry.get("predicted") == "no pothole":
            missed.append(entry)

        entry = {"image": line.removeprefix("Image: ")}
    elif line.startswith("Actual: "):
        entry["actual"] = line.removeprefix("Actual: ")
    elif line.startswith("Predicted: "):
        entry["predicted"] = line.removeprefix("Predicted: ")

if entry and entry.get("actual") == "pothole" and entry.get("predicted") == "no pothole":
    missed.append(entry)

print(f"Images to inspect: {len(missed)}")

for index, item in enumerate(missed, start=1):
    path = Path(item["image"])

    print(f"\nImage {index}/{len(missed)}")
    print(f"Actual label: {item['actual']}")
    print(f"Model prediction: {item['predicted']}")
    print(f"File: {path.name}")

    with Image.open(path) as original:
        image = ImageOps.exif_transpose(original).convert("RGB")
        image.show()

    input("Inspect the image, then press Enter for the next one...")

