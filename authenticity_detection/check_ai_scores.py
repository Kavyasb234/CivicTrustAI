"""Print AI-detector scores for every image in a folder.

Usage:  python check_ai_scores.py test_images/real
        python check_ai_scores.py test_images/ai_generated
Real photos should score LOW and AI images HIGH.
Columns: full size | shrunk to 32x32 | auto (what the module really uses)
"""
import os
import sys
from src.ai_detector import detect_ai_generated

folder = sys.argv[1]
print(f"{'file':36} {'full':>8} {'shrunk32':>9} {'AUTO':>8}")
for name in sorted(os.listdir(folder)):
    if name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        path = os.path.join(folder, name)
        full = detect_ai_generated(path, downscale=None)["score"]
        small = detect_ai_generated(path, downscale=32)["score"]
        auto = detect_ai_generated(path)["score"]
        print(f"{name[:36]:36} {full:>8} {small:>9} {auto:>8}")
