
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw
import math

root = Path("datasets/pothole-detection/test/pothole")
output = Path("models/label_review")
output.mkdir(parents=True, exist_ok=True)

extensions = {".jpg", ".jpeg", ".png", ".webp"}
files = sorted(
    p for p in root.iterdir()
    if p.is_file() and p.suffix.lower() in extensions
)[:20]

if not files:
    raise FileNotFoundError(f"No images found in {root.resolve()}")

width, height = 320, 250
columns = 3
rows = math.ceil(len(files) / columns)

sheet = Image.new(
    "RGB",
    (columns * width, rows * height),
    "white",
)
draw = ImageDraw.Draw(sheet)

for i, path in enumerate(files):
    with Image.open(path) as original:
        image = ImageOps.exif_transpose(original).convert("RGB")
        image.thumbnail((width - 20, height - 55))

    x = (i % columns) * width
    y = (i // columns) * height

    sheet.paste(image, (x + 10, y + 5))
    draw.text(
        (x + 10, y + height - 40),
        f"Image {i + 1}: {path.name[:28]}",
        fill="black",
    )

destination = output / "test_pothole_sample.jpg"
sheet.save(destination, quality=95)

print(f"Images included: {len(files)}")
print(f"Saved to: {destination.resolve()}")

