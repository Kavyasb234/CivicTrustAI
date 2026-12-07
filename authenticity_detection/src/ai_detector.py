"""AI-generated image detector (ResNet18 binary classifier).

Weights are created by train_ai_detector.py and saved to models/ai_detector.pt.
The checkpoint remembers how images must be prepared ("downscale"):
  * None -> full image is resized to 224x224 (model trained on full-size photos)
  * 32   -> image is first shrunk to 32x32 (older model trained on tiny CIFAKE images)
If the weights file is missing, the detector reports "unavailable" instead of guessing.
"""
import os
from PIL import Image

WEIGHTS_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "models", "ai_detector.pt"))
IMAGENET_MEAN, IMAGENET_STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]
_cache = {}


def prepare_image(img, downscale=None):
    """Return the RGB image, shrunk to downscale x downscale if requested."""
    img = img.convert("RGB")
    if downscale:
        img = img.resize((downscale, downscale), Image.LANCZOS)
    return img


def build_model():
    import torch.nn as nn
    from torchvision import models
    m = models.resnet18(weights=None)
    m.fc = nn.Linear(m.fc.in_features, 1)  # one output = probability image is AI-generated
    return m


def get_transform(img_size=224):
    from torchvision import transforms
    return transforms.Compose([
        transforms.Resize((img_size, img_size)),
        transforms.ToTensor(),
        transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ])


def _load():
    if "model" in _cache:
        return _cache["model"], _cache["tf"]
    if not os.path.exists(WEIGHTS_PATH):
        _cache.update(model=None, tf=None, downscale=None)
        return None, None
    import torch
    ckpt = torch.load(WEIGHTS_PATH, map_location="cpu")
    model = build_model()
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    _cache.update(model=model, tf=get_transform(ckpt.get("img_size", 224)),
                  downscale=ckpt.get("downscale", 32))  # old CIFAKE checkpoints have no key -> 32
    return model, _cache["tf"]


def detect_ai_generated(image_path: str, downscale="auto") -> dict:
    """downscale='auto' uses the setting stored with the trained weights."""
    try:
        model, tf = _load()
    except Exception as exc:
        return {"score": None, "label": "unavailable", "note": f"Could not load AI detector: {exc}"}
    if model is None:
        return {"score": None, "label": "unavailable",
                "note": "AI detector weights not found (models/ai_detector.pt). Run train_ai_detector.py."}
    import torch
    if downscale == "auto":
        downscale = _cache.get("downscale")
    img = prepare_image(Image.open(image_path), downscale)
    with torch.no_grad():
        score = torch.sigmoid(model(tf(img).unsqueeze(0))).item()
    return {
        "score": round(score, 4),
        "label": "likely_ai_generated" if score >= 0.5 else "not_detected_as_ai_generated",
        "note": ("Experimental pixel-based score: unreliable on phone photos, screenshots and newer "
                 "generators. The final verdict never relies on it alone."),
    }
