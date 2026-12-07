"""Image comparison module for CivicTrust AI.

Compares the original complaint image with the resolution image
using perceptual hashing (pHash) and SSIM.
These scores only HELP a human reviewer. They cannot prove an
issue is resolved (lighting, angle and quality change the scores).
"""

import sys

import cv2
import imagehash
import numpy as np
from PIL import Image
from skimage.metrics import structural_similarity


def load_image(path):
    """Open an image file and return it as an RGB image."""
    try:
        return Image.open(path).convert("RGB")
    except FileNotFoundError:
        raise FileNotFoundError(f"Image not found: {path}")
    except Exception as error:
        raise ValueError(f"Could not open image {path}: {error}")


def phash_distance(img1, img2):
    """pHash distance: 0 = identical, up to 64 = very different."""
    return int(imagehash.phash(img1) - imagehash.phash(img2))


def ssim_score(img1, img2, size=(512, 512)):
    """SSIM score: 1.0 = identical, near 0 = very different."""
    gray1 = cv2.cvtColor(np.array(img1.resize(size)), cv2.COLOR_RGB2GRAY)
    gray2 = cv2.cvtColor(np.array(img2.resize(size)), cv2.COLOR_RGB2GRAY)
    return float(structural_similarity(gray1, gray2))


def compare_images(path1, path2):
    """Compare two images and return a result dictionary."""
    img1 = load_image(path1)
    img2 = load_image(path2)

    distance = phash_distance(img1, img2)
    ssim_value = ssim_score(img1, img2)

    if ssim_value >= 0.90 and distance <= 5:
        verdict = "Almost identical - scene looks unchanged"
    elif ssim_value >= 0.50 and distance <= 20:
        verdict = "Somewhat similar - same area, some changes"
    else:
        verdict = "Very different - changed or different location"

    return {
        "phash_distance": distance,
        "ssim": round(ssim_value, 3),
        "verdict": verdict,
        "needs_human_review": True,
        "note": "Scores cannot prove resolution. A person must confirm.",
    }


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python image_comparison.py image1 image2")
    else:
        print(compare_images(sys.argv[1], sys.argv[2]))