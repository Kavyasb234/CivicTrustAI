"""Build a binary water-leakage dataset for classification.

Classes:
    water_leakage     -> leaking / broken pipes, public taps, water connections
    no_water_leakage  -> negative examples (no visible leak)

Positives are pulled from raw_positive/ (fetched from CC-licensed sources with
fetch_data.py). Negatives combine:
  - raw_negative/  : water present but not a leak (puddles, rainwater, wet
                     pavement) -> hard negatives
  - culvert "clear" images (no leaking water)

Run fetch_data.py first, then run this script from this folder.
"""

from pathlib import Path
from collections import Counter
import csv
import re
import shutil

from PIL import Image
from sklearn.model_selection import StratifiedGroupKFold

POSITIVE_DIR = Path("raw_positive")

NEGATIVE_DIRS = [
    Path("raw_negative"),
    Path.home()
    / "Downloads/Culvert_Visual_Blockage_Assessment_Datasets/"
      "Visual_Hydraulics_Lab_Blockage_Dataset (VHBD)/"
      "Culvert_Opening_Blockage_Classification/clear",
    Path.home()
    / "Downloads/Culvert_Visual_Blockage_Assessment_Datasets/"
      "Synthetic_Images_of_Culverts (SIC)/"
      "Culvert_Opening_Blockage_Classification/clear",
]

OUTPUT = Path("dataset")

POS_LABEL = "water_leakage"
NEG_LABEL = "no_water_leakage"

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def image_files(folder):
    return [
        path
        for path in folder.rglob("*")
        if path.suffix.lower() in IMAGE_SUFFIXES
    ]


def group_id(path, label):
    """Group augmented variants of the same source frame to avoid leakage."""
    name = path.stem

    if label == NEG_LABEL:
        return re.sub(r"_box_\d+$", "", name)

    # Roboflow augmentation suffix, e.g. image_jpg.rf.<hash>
    return name.split(".rf.")[0]


records = []

if not POSITIVE_DIR.exists() or not image_files(POSITIVE_DIR):
    raise SystemExit(
        "No positive images found. Run fetch_data.py (needs ROBOFLOW_API_KEY) first."
    )

for path in image_files(POSITIVE_DIR):
    records.append({
        "file": path,
        "label": POS_LABEL,
        "group": group_id(path, POS_LABEL),
    })

for folder in NEGATIVE_DIRS:
    if not folder.exists():
        print("Missing negatives folder, skipping:", folder)
        continue

    for path in image_files(folder):
        records.append({
            "file": path,
            "label": NEG_LABEL,
            "group": group_id(path, NEG_LABEL),
        })

if not any(r["label"] == NEG_LABEL for r in records):
    raise SystemExit("No negative images found.")

# Verify readability and drop broken files
usable = []

for record in records:
    try:
        with Image.open(record["file"]) as image:
            image.verify()
        usable.append(record)
    except Exception:
        print("Skipping unreadable image:", record["file"])

records = usable

if OUTPUT.exists() and any(OUTPUT.rglob("*.png")) or (
    OUTPUT.exists() and any(OUTPUT.rglob("*.jpg"))
):
    raise SystemExit(
        "dataset/ already contains images. No files were changed. "
        "Move or delete it before re-preparing."
    )

# Group-aware, stratified split: ~20% test, then ~16% of the rest for validation.
X = list(range(len(records)))
y = [r["label"] for r in records]
groups = [r["group"] for r in records]

outer = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)
train_val_idx, test_idx = next(outer.split(X, y, groups))

inner = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=43)
train_rel, val_rel = next(
    inner.split(
        train_val_idx,
        [records[i]["label"] for i in train_val_idx],
        [records[i]["group"] for i in train_val_idx],
    )
)

train_idx = [train_val_idx[i] for i in train_rel]
val_idx = [train_val_idx[i] for i in val_rel]

splits = {"train": train_idx, "val": val_idx, "test": test_idx}

# Ensure no group leaks across splits
group_split = {}
for split_name, indices in splits.items():
    for index in indices:
        group = records[index]["group"]
        if group in group_split and group_split[group] != split_name:
            raise SystemExit(f"Group leakage detected: {group}")
        group_split[group] = split_name

OUTPUT.mkdir(parents=True, exist_ok=True)
manifest = []

for split_name, indices in splits.items():
    for index in indices:
        record = records[index]
        destination_folder = OUTPUT / split_name / record["label"]
        destination_folder.mkdir(parents=True, exist_ok=True)

        destination = destination_folder / record["file"].name
        counter = 1
        while destination.exists():
            destination = destination_folder / (
                f"{record['file'].stem}_{counter}{record['file'].suffix}"
            )
            counter += 1

        shutil.copy2(record["file"], destination)

        manifest.append({
            "split": split_name,
            "label": record["label"],
            "group": record["group"],
            "original_file": str(record["file"]),
            "prepared_file": str(destination),
        })

with (OUTPUT / "manifest.csv").open("w", newline="") as csvfile:
    writer = csv.DictWriter(csvfile, fieldnames=manifest[0].keys())
    writer.writeheader()
    writer.writerows(manifest)

print("\nDATASET PREPARATION COMPLETE")
print("--------------------------------")

for split_name, indices in splits.items():
    counts = Counter(records[i]["label"] for i in indices)
    print(f"\n{split_name.upper()}")
    print("Total images:", len(indices))
    print("Water leakage:", counts[POS_LABEL])
    print("No water leakage:", counts[NEG_LABEL])

print("\nTotal copied images:", len(manifest))
print("Dataset folder:", OUTPUT.resolve())
