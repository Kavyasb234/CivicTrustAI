
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw
import math

ROOT = Path("datasets/pothole-detection/train/pothole")
OUTPUT = Path("models/label_review")
OUTPUT.mkdir(parents=True, exist_ok=True)

extensions = {".jpg", ".jpeg", ".png", ".webp"}
files = sorted(
    p for p in ROOT.iterdir()
    if p.is_file() and p.suffix.lower() in extensions
)

width, height = 240, 200
columns = 4
rows = math.ceil(len(files) / columns)

sheet = Image.new(
    "RGB",
    (columns * width, rows * height),
    "white",
)
draw = ImageDraw.Draw(sheet)

for i, path in enumerate(files):
    try:
        with Image.open(path) as original:
            image = ImageOps.exif_transpose(original).convert("RGB")
            image.thumbnail((width - 10, height - 35))

        x = (i % columns) * width
        y = (i // columns) * height

        sheet.paste(image, (x + 5, y + 5))
        draw.text(
            (x + 5, y + height - 25),
            f"Image {i + 1}: {path.name[:20]}",
            fill="black",
        )
    except Exception as exc:
        print(f"Could not read {path.name}: {exc}")

destination = OUTPUT / "training_potholes_contact_sheet.jpg"
sheet.save(destination, quality=90)

print(f"Images processed: {len(files)}")
print(f"Contact sheet saved to: {destination.resolve()}")

