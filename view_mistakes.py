
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw
import math

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "models" / "pothole_misclassifications.txt"
OUTPUT = ROOT / "models" / "pothole_mistakes_contact_sheet.jpg"

entries = []

with REPORT.open("r", encoding="utf-8") as file:
    lines = file.read().splitlines()

entry = {}

for line in lines:
    if line.startswith("Image: "):
        if entry:
            entries.append(entry)
        entry = {"image": line.removeprefix("Image: ")}
    elif line.startswith("Actual: "):
        entry["actual"] = line.removeprefix("Actual: ")
    elif line.startswith("Predicted: "):
        entry["predicted"] = line.removeprefix("Predicted: ")

if entry:
    entries.append(entry)

if not entries:
    raise RuntimeError("No misclassified images found in the report.")

thumb_w, thumb_h = 240, 180
label_h = 55
columns = 3
rows = math.ceil(len(entries) / columns)

sheet = Image.new(
    "RGB",
    (columns * thumb_w, rows * (thumb_h + label_h)),
    "white",
)
draw = ImageDraw.Draw(sheet)

for i, item in enumerate(entries):
    image_path = Path(item["image"])

    with Image.open(image_path) as original:
        image = ImageOps.exif_transpose(original).convert("RGB")
        image.thumbnail((thumb_w - 10, thumb_h - 10))

    x = (i % columns) * thumb_w
    y = (i // columns) * (thumb_h + label_h)

    sheet.paste(image, (x + (thumb_w - image.width) // 2, y + 5))

    draw.text(
        (x + 5, y + thumb_h),
        f"Actual: {item['actual']}",
        fill="black",
    )
    draw.text(
        (x + 5, y + thumb_h + 18),
        f"Predicted: {item['predicted']}",
        fill="black",
    )

sheet.save(OUTPUT, quality=90)
print(f"Contact sheet saved to: {OUTPUT}")
print(f"Images included: {len(entries)}")

