"""Prediction entry point.

Backend usage (FastAPI):
    from authenticity_detection.predict import analyze_image
    result = analyze_image("path/to/image.jpg")

Command line:
    python predict.py image1.jpg image2.png
"""
import json
import sys

try:                                   # works as package import ...
    from .src.exif_analyzer import analyze_exif
    from .src.manipulation import detect_manipulation
    from .src.ai_detector import detect_ai_generated
    from .src.fusion import fuse, UNCERTAIN
except ImportError:                    # ... and when run directly
    from src.exif_analyzer import analyze_exif
    from src.manipulation import detect_manipulation
    from src.ai_detector import detect_ai_generated
    from src.fusion import fuse, UNCERTAIN


def _generator_like_size(w: int, h: int) -> bool:
    """AI generators usually output sizes that are multiples of 64 (512, 768, 1024...).
    Phone photos (e.g. 4000x3000) rarely are. Only used as a SUPPORTING signal."""
    return w % 64 == 0 and h % 64 == 0 and 512 <= max(w, h) <= 2048


def analyze_image(image_path: str) -> dict:
    """Return a structured authenticity result for one image. Never raises."""
    image_path = str(image_path)
    try:
        exif = analyze_exif(image_path)
        from PIL import Image
        with Image.open(image_path) as im:
            exif["image_size"] = [im.width, im.height]
            exif["generator_like_size"] = _generator_like_size(im.width, im.height)
        manip = detect_manipulation(image_path)
        ai = detect_ai_generated(image_path)
        final = fuse(ai, manip, exif)
        return {
            "image_path": image_path,
            "verdict": final["verdict"],
            "confidence": final["confidence"],
            "needs_manual_review": final["needs_manual_review"],
            "reasons": final["reasons"],
            "ai_generated": ai,
            "manipulation": manip,
            "exif": exif,
            "error": None,
        }
    except Exception as exc:  # unreadable / corrupt file -> manual review, not a crash
        return {
            "image_path": image_path,
            "verdict": UNCERTAIN,
            "confidence": "low",
            "needs_manual_review": True,
            "reasons": [f"Image could not be analysed: {exc}"],
            "ai_generated": None,
            "manipulation": None,
            "exif": None,
            "error": str(exc),
        }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python predict.py <image_path> [more images...]")
        sys.exit(1)
    for p in sys.argv[1:]:
        print(json.dumps(analyze_image(p), indent=2))
