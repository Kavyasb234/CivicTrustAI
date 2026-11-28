"""Image manipulation (tampering) detection using Error Level Analysis (ELA).

Idea: re-save the image as JPEG at a fixed quality and look at the difference.
A region that was pasted/edited often compresses differently from the rest, so
the ELA error is *unevenly* distributed. Normal compression or resizing
changes the whole image evenly, so we look at LOCAL inconsistency, not at the
overall error level.

Two modes:
  * trained model  -> models/manipulation_model.joblib (made by train_manipulation.py)
  * heuristic only -> used when no trained model file exists
"""
import io
import os
import numpy as np
from PIL import Image, ImageChops

MODEL_PATH = os.path.join(os.path.dirname(__file__), "..", "models", "manipulation_model.joblib")
FEATURE_NAMES = ["ela_mean", "ela_std", "ela_p99", "frac_high", "block_cv",
                 "block_max_ratio", "top_blocks_ratio"]
_model_cache = {}


def _ela_map(img: Image.Image, quality: int = 90, max_side: int = 1024) -> np.ndarray:
    img = img.convert("RGB")
    if max(img.size) > max_side:  # speed + makes results size-independent
        scale = max_side / max(img.size)
        img = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    buf.seek(0)
    diff = ImageChops.difference(img, Image.open(buf).convert("RGB"))
    return np.asarray(diff, dtype=np.float32).mean(axis=2)  # grayscale error map


def extract_features(image_path: str) -> np.ndarray:
    ela = _ela_map(Image.open(image_path))
    h, w = ela.shape
    bs = 32
    hb, wb = max(h // bs, 1), max(w // bs, 1)
    blocks = ela[: hb * bs, : wb * bs].reshape(hb, bs, wb, bs).mean(axis=(1, 3)).ravel()
    eps = 1e-6
    mean = float(ela.mean())
    top_k = max(int(len(blocks) * 0.05), 1)
    feats = [
        mean,
        float(ela.std()),
        float(np.percentile(ela, 99)),
        float((ela > 3 * mean + 2).mean()),
        float(blocks.std() / (blocks.mean() + eps)),
        float(blocks.max() / (np.median(blocks) + eps)),
        float(np.sort(blocks)[-top_k:].mean() / (blocks.mean() + eps)),
    ]
    return np.array(feats, dtype=np.float32)


def _heuristic_score(f: np.ndarray) -> float:
    block_cv, max_ratio, top_ratio = f[4], f[5], f[6]
    # Uneven error across blocks => possible local edit. Even error => normal.
    s = 0.5 * (block_cv - 0.8) + 0.15 * (max_ratio - 4) + 0.3 * (top_ratio - 2)
    return float(1 / (1 + np.exp(-s)))


def _load_model():
    if "m" not in _model_cache:
        path = os.path.abspath(MODEL_PATH)
        if os.path.exists(path):
            import joblib
            _model_cache["m"] = joblib.load(path)
        else:
            _model_cache["m"] = None
    return _model_cache["m"]


def detect_manipulation(image_path: str) -> dict:
    feats = extract_features(image_path)
    model = _load_model()
    if model is not None:
        score = float(model.predict_proba(feats.reshape(1, -1))[0][1])
        source = "trained_model"
    else:
        score = _heuristic_score(feats)
        source = "heuristic_ela"
    is_jpeg = (Image.open(image_path).format or "").upper() in ("JPEG", "JPG")
    note = None
    if not is_jpeg:
        note = "Not a JPEG (PNG/screenshot etc.): ELA is less reliable, so confidence is reduced."
        score = 0.5 * score + 0.5 * 0.2  # pull toward 'not suspicious' for non-JPEG
    return {
        "score": round(score, 4),
        "label": "possible_manipulation" if score >= 0.6 else "no_clear_manipulation",
        "source": source,
        "note": note,
    }
