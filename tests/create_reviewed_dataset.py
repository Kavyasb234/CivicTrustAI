from pathlib import Path
import csv
import shutil

BASE_DIR = Path(__file__).resolve().parent.parent

SOURCE_DIR = BASE_DIR / "datasets" / "pothole-detection" / "test"

REVIEW_CSV = (
    BASE_DIR / "models" / "label_review"
    / "pothole_manual_review.csv"
)

OUTPUT_DIR = (
    BASE_DIR / "datasets" / "pothole-reviewed-test"
)

# Create destination folders
(OUTPUT_DIR / "pothole").mkdir(parents=True, exist_ok=True)
(OUTPUT_DIR / "no pothole").mkdir(parents=True, exist_ok=True)

# Read manual decisions
with open(REVIEW_CSV, newline="", encoding="utf-8") as file:
    reviews = list(csv.DictReader(file))

review_map = {
    row["image"]: row["reviewed_label"]
    for row in reviews
}

if any(label == "Not Reviewed" or label == "not sure"
       for label in review_map.values()):
    raise ValueError("Some images have not been confidently reviewed.")

copied = 0

# Copy all original test images into reviewed dataset
for original_label in ["pothole", "no pothole"]:

    source_folder = SOURCE_DIR / original_label

    for image in source_folder.iterdir():

        if not image.is_file():
            continue

        if image.suffix.lower() not in [".jpg", ".jpeg", ".png"]:
            continue

        final_label = review_map.get(image.name, original_label)

        if final_label not in ["pothole", "no pothole"]:
            raise ValueError(f"Invalid label: {final_label}")

        destination = OUTPUT_DIR / final_label / image.name

        shutil.copy2(image, destination)
        copied += 1

print("Reviewed dataset created successfully!")
print("Images copied:", copied)
print("Location:", OUTPUT_DIR)
print("Original dataset was not modified.")